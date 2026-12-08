"""The panel's HTTP server, over real sockets on an ephemeral port."""

from __future__ import annotations

import http.client
import json
import shutil
import ssl
import subprocess
import threading
from collections.abc import Iterator
from pathlib import Path

import pytest

from r1_emulator.cpu import Machine
from r1_emulator.panel.runner import Runner
from r1_emulator.panel.server import STREAM_LIMIT, PanelServer, serve
from r1_emulator.panel.state import PanelState

ALICE = "alice-client-token-0123456789"
BOB = "bob-client-token-0123456789"


class Clock:
    def __init__(self) -> None:
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now


class Site:
    """A running server and helpers to talk to it."""

    def __init__(self, server: PanelServer, runner: Runner) -> None:
        self.server = server
        self.runner = runner
        self.port = server.server_address[1]

    def conn(self) -> http.client.HTTPConnection:
        return http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)

    def request(
        self,
        method: str,
        path: str,
        body: bytes | None = None,
        client: str | None = None,
        headers: dict[str, str] | None = None,
    ) -> tuple[int, bytes, http.client.HTTPResponse]:
        hdrs = dict(headers or {})
        if client:
            hdrs["Cookie"] = f"r1client={client}"
        c = self.conn()
        c.request(method, path, body, hdrs)
        r = c.getresponse()
        data = r.read()
        c.close()
        return r.status, data, r

    def action(self, client: str, obj: object) -> int:
        return self.request(
            "POST", "/action", json.dumps(obj).encode(), client
        )[0]

    def events(
        self, client: str
    ) -> tuple[http.client.HTTPConnection, http.client.HTTPResponse]:
        c = self.conn()
        c.request("GET", "/events", headers={"Cookie": f"r1client={client}"})
        return c, c.getresponse()


def read_event(resp: http.client.HTTPResponse) -> dict[str, object]:
    while True:
        line = resp.readline()
        assert line, "stream closed"
        if line.startswith(b"data: "):
            resp.readline()
            event: dict[str, object] = json.loads(line[6:])
            return event


@pytest.fixture
def clock() -> Clock:
    return Clock()


def start(
    clock: Clock,
    *,
    access_key: str | None = None,
    certfile: str | None = None,
    keyfile: str | None = None,
) -> Iterator[Site]:
    runner = Runner(Machine(), PanelState())
    server = serve(
        runner,
        "127.0.0.1",
        0,
        clock=clock,
        access_key=access_key,
        certfile=certfile,
        keyfile=keyfile,
    )
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    yield Site(server, runner)
    server.shutdown()
    server.server_close()
    thread.join(5)
    assert not thread.is_alive()


@pytest.fixture
def site(clock: Clock) -> Iterator[Site]:
    yield from start(clock)


def test_index_and_static_served(site: Site) -> None:
    status, body, resp = site.request("GET", "/")
    assert status == 200
    assert resp.getheader("Content-Type", "").startswith("text/html")
    assert b"<html" in body
    assert "r1client=" in resp.getheader("Set-Cookie", "")
    assert "HttpOnly" in resp.getheader("Set-Cookie", "")
    status, body2, resp = site.request("GET", "/static/index.html")
    assert (status, body2) == (200, body)


@pytest.mark.parametrize(
    "path",
    [
        "/static/../server.py",
        "/static/%2e%2e/server.py",
        "/static/..%2fserver.py",
        "/static/",
        "/static/missing.js",
        "/nowhere",
    ],
)
def test_static_traversal_refused(site: Site, path: str) -> None:
    assert site.request("GET", path)[0] == 404


def test_events_stream_snapshot(site: Site) -> None:
    c, resp = site.events(ALICE)
    assert resp.status == 200
    assert resp.getheader("Content-Type") == "text/event-stream"
    event = read_event(resp)
    assert event["you"] == "operator"
    assert event["control_free"] is False
    assert "lamps" in event
    assert "you" not in site.runner.state.snapshot()  # shared dict untouched
    site.runner.publish()
    assert read_event(resp)["you"] == "operator"
    c.close()


def test_first_client_operates_second_watches(site: Site) -> None:
    c1, r1 = site.events(ALICE)
    assert read_event(r1)["you"] == "operator"
    c2, r2 = site.events(BOB)
    event = read_event(r2)
    assert (event["you"], event["control_free"]) == ("watcher", False)
    c1.close()
    c2.close()


def test_watcher_action_refused(site: Site) -> None:
    c1, r1 = site.events(ALICE)
    read_event(r1)
    c2, r2 = site.events(BOB)
    read_event(r2)
    assert site.action(BOB, {"type": "power"}) == 403
    assert site.request("POST", "/reader", b"0 0\n", BOB)[0] == 403
    assert site.request("POST", "/take-control", None, BOB)[0] == 409
    assert site.request("GET", "/punch", None, BOB)[0] == 200
    assert site.action(ALICE, {"type": "power"}) == 204
    assert site.request("POST", "/action", b"{}")[0] == 403  # no cookie
    c1.close()
    c2.close()


def test_take_control_after_operator_leaves(site: Site) -> None:
    c1, r1 = site.events(ALICE)
    read_event(r1)
    c2, r2 = site.events(BOB)
    read_event(r2)
    c1.close()
    r1.close()
    # Bob's stream hears that control is free.
    event = read_event(r2)
    assert (event["you"], event["control_free"]) == ("watcher", True)
    assert site.request("POST", "/take-control", None, BOB)[0] == 204
    assert read_event(r2)["you"] == "operator"
    assert site.action(BOB, {"type": "power"}) == 204
    c2.close()


def test_idle_operator_loses_control(site: Site, clock: Clock) -> None:
    c1, r1 = site.events(ALICE)
    read_event(r1)
    c2, r2 = site.events(BOB)
    read_event(r2)
    clock.now += 599
    assert site.action(ALICE, {"type": "power"}) == 204  # resets
    clock.now += 599
    assert site.request("POST", "/take-control", None, BOB)[0] == 409
    clock.now += 2
    assert site.request("POST", "/take-control", None, BOB)[0] == 204
    assert site.action(ALICE, {"type": "power"}) == 403
    c1.close()
    c2.close()


def test_bad_action_rejected(site: Site) -> None:
    c, r = site.events(ALICE)
    read_event(r)
    status, body, _ = site.request(
        "POST", "/action", b'{"type": "nope"}', ALICE
    )
    assert status == 400
    assert b"nope" in body
    assert site.request("POST", "/action", b"not json", ALICE)[0] == 400
    assert site.request("POST", "/action", b"x" * 70000, ALICE)[0] == 413
    c.close()


def test_bad_upload_rejected(site: Site) -> None:
    c, r = site.events(ALICE)
    read_event(r)
    assert site.request("POST", "/reader", b"zz zz\n", ALICE)[0] == 400
    assert site.request("POST", "/reader", b"", ALICE)[0] == 400
    assert site.request("POST", "/reader", b"\xff\xfe", ALICE)[0] == 400
    assert (
        site.request("POST", "/reader", b"0 1\n7777777 1\n", ALICE)[0] == 400
    )
    big = b"0 1\n" * (5 * 1024 * 1024 // 4)
    assert site.request("POST", "/reader", big, ALICE)[0] == 413
    good = b"100 01 00000 00 4000 00000\n"
    assert site.request("POST", "/reader", good, ALICE)[0] == 204
    c.close()


def test_missing_length_refused(site: Site) -> None:
    c, r = site.events(ALICE)
    read_event(r)
    raw = site.conn()
    raw.putrequest("POST", "/reader")
    raw.putheader("Cookie", f"r1client={ALICE}")
    raw.endheaders()
    assert raw.getresponse().status == 411
    raw.close()
    c.close()


def test_access_key_required(clock: Clock) -> None:
    for site in start(clock, access_key="s3cret key"):
        assert site.server.url.endswith("/?key=s3cret%20key")
        assert site.request("GET", "/")[0] == 403
        assert site.request("GET", "/?key=wrong")[0] == 403
        status, _, resp = site.request("GET", "/?key=s3cret%20key")
        assert status == 200
        cookies = resp.headers.get_all("Set-Cookie") or []
        key_cookie = next(c for c in cookies if c.startswith("r1key="))
        assert "HttpOnly" in key_cookie
        assert "SameSite=Strict" in key_cookie
        cookie = key_cookie.split(";")[0]
        status, _, _ = site.request("GET", "/", headers={"Cookie": cookie})
        assert status == 200
        assert site.request("POST", "/take-control", None, ALICE)[0] == 403


@pytest.mark.skipif(shutil.which("openssl") is None, reason="needs openssl")
def test_tls_serves_https(clock: Clock, tmp_path: Path) -> None:
    cert, key = tmp_path / "c.pem", tmp_path / "k.pem"
    subprocess.run(
        [
            "openssl",
            "req",
            "-x509",
            "-newkey",
            "rsa:2048",
            "-nodes",
            "-keyout",
            str(key),
            "-out",
            str(cert),
            "-days",
            "1",
            "-subj",
            "/CN=localhost",
        ],
        check=True,
        capture_output=True,
    )
    for site in start(clock, certfile=str(cert), keyfile=str(key)):
        assert site.server.url.startswith("https://")
        ctx = ssl.create_default_context(cafile=str(cert))
        c = http.client.HTTPSConnection(
            "localhost", site.port, context=ctx, timeout=10
        )
        c.request("GET", "/")
        r = c.getresponse()
        assert r.status == 200
        assert "Secure" in r.getheader("Set-Cookie", "")
        c.close()


def test_cert_without_key_refused(clock: Clock) -> None:
    with pytest.raises(ValueError, match="both"):
        serve(Runner(Machine(), PanelState()), "127.0.0.1", 0, certfile="x")


def test_too_many_streams_503(site: Site) -> None:
    opened = []
    for i in range(STREAM_LIMIT):
        c, r = site.events(f"client-token-{i:016d}")
        assert r.status == 200
        read_event(r)
        opened.append(c)
    c, r = site.events("one-too-many-client-0123")
    assert r.status == 503
    c.close()
    opened.pop().close()  # a slot frees when a stream closes
    for _ in range(50):
        c, r = site.events("one-too-many-client-0123")
        if r.status == 200:
            break
        c.close()
        threading.Event().wait(0.1)
    assert r.status == 200
    c.close()
    for o in opened:
        o.close()


def test_shutdown_with_open_stream_does_not_hang(clock: Clock) -> None:
    for site in start(clock):
        _, r = site.events(ALICE)
        read_event(r)
    # the fixture's teardown asserted the serve thread ended
