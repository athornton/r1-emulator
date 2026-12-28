"""The panel's HTTP server: a snapshot stream out, operator actions in.

Browsers open ``GET /events`` (Server-Sent Events) and receive a ``state``
event for each snapshot the runner publishes.  Actions arrive as JSON
POST requests.  One client at a time is the operator (`Control`); everyone
else watches, and the server refuses a watcher's input.

Clients are told apart by an ``r1client`` cookie holding a random token,
set on the first GET.  It is ``SameSite=Strict`` so another site's page
cannot make the browser act as the operator.  Only the standard library is
used; the server is meant to be reachable from the Internet, so every body
and connection count is capped.
"""

from __future__ import annotations

import contextlib
import hmac
import importlib.resources
import json
import re
import secrets
import select
import socket
import ssl
import sys
import threading
import time
from collections.abc import Callable
from http import HTTPStatus
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, override
from urllib.parse import parse_qs, quote, unquote, urlsplit

from .. import octfile
from ..cpu import MEMORY_SIZE
from ..devices import self_loading_tape
from .runner import QueueFull, Runner
from .state import parse_action

__all__ = [
    "ACTION_LIMIT",
    "HEARTBEAT_SECONDS",
    "IDLE_SECONDS",
    "READER_LIMIT",
    "STREAM_LIMIT",
    "STREAM_PER_ADDRESS_LIMIT",
    "Control",
    "PanelServer",
    "serve",
]

#: Largest ``.oct`` upload accepted, in bytes.
READER_LIMIT = 4 * 1024 * 1024
#: Largest action body accepted, in bytes.
ACTION_LIMIT = 64 * 1024
#: Most event streams open at once.
STREAM_LIMIT = 32
#: Most event streams open from one client address.  Behind a reverse proxy
#: every client shares the proxy's address, so raise this there.
STREAM_PER_ADDRESS_LIMIT = 4
#: Most connections being served at once (streams included); more are
#: closed unanswered.
CONNECTION_LIMIT = 64 + STREAM_LIMIT
#: Seconds a client has to send its request line and headers.
HEADER_SECONDS = 10.0
#: Seconds a client has to send a request body.
BODY_SECONDS = 60.0
#: Seconds without an action after which the operator loses control.
IDLE_SECONDS = 600.0
#: Seconds of quiet after which a stream sends a comment to keep alive.
HEARTBEAT_SECONDS = 15.0

#: How long a stream waits for a snapshot before checking for shutdown,
#: a change of operator or a closed connection.
_POLL_SECONDS = 0.5
#: Seconds a connection may stall in a read or write.
_SOCKET_TIMEOUT = 30.0
#: Over-long bodies up to this size are read and dropped, so that the
#: client sees our refusal rather than a reset connection.
_DRAIN_LIMIT = 1024 * 1024

_CLIENT_COOKIE = "r1client"
_KEY_COOKIE = "r1key"
_TOKEN = re.compile(r"[A-Za-z0-9_-]{16,64}")
_TYPES = {
    ".html": "text/html; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".js": "text/javascript; charset=utf-8",
    ".svg": "image/svg+xml",
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".ico": "image/x-icon",
    ".json": "application/json",
}


class Control:
    """Who operates the panel.

    The operator is the client that opened an event stream while control
    was free (or took control).  Control becomes free when the operator's
    last stream closes or no action has come from it for `IDLE_SECONDS`.
    All methods are thread-safe.

    Parameters
    ----------
    clock
        Monotonic seconds; replaced in tests.
    idle
        Seconds of inaction after which the operator loses control.
    """

    def __init__(
        self,
        clock: Callable[[], float] = time.monotonic,
        idle: float = IDLE_SECONDS,
    ) -> None:
        self._clock = clock
        self._idle = idle
        self._lock = threading.Lock()
        self._operator: str | None = None
        self._last_action = 0.0
        self._streams: dict[str, int] = {}

    def _expire(self) -> None:
        if (
            self._operator is not None
            and self._clock() - self._last_action >= self._idle
        ):
            self._operator = None

    def _claim(self, client: str) -> None:
        self._operator = client
        self._last_action = self._clock()

    def is_free(self) -> bool:
        """Whether nobody holds control."""
        with self._lock:
            self._expire()
            return self._operator is None

    def is_operator(self, client: str | None) -> bool:
        """Whether ``client`` holds control now."""
        with self._lock:
            self._expire()
            return client is not None and client == self._operator

    def stream_opened(self, client: str) -> None:
        """Note an open stream; the client operates if control is free."""
        with self._lock:
            self._expire()
            self._streams[client] = self._streams.get(client, 0) + 1
            if self._operator is None:
                self._claim(client)

    def stream_closed(self, client: str) -> None:
        """Note a closed stream; the operator's last one frees control."""
        with self._lock:
            left = self._streams.get(client, 0) - 1
            if left > 0:
                self._streams[client] = left
                return
            self._streams.pop(client, None)
            if self._operator == client:
                self._operator = None

    def note_action(self, client: str) -> None:
        """Record an action from the operator (resets the idle time)."""
        with self._lock:
            if self._operator == client:
                self._last_action = self._clock()

    def take(self, client: str) -> bool:
        """Take control if it is free or already yours."""
        with self._lock:
            self._expire()
            if self._operator in (None, client):
                self._claim(client)
                return True
            return False


class PanelServer(ThreadingHTTPServer):
    """The HTTP server; build it with `serve`.

    Attributes
    ----------
    runner
        The runner that owns the machine.
    control
        Who operates.
    access_key
        The key requests must carry, or `None` for open access.
    tls
        Whether connections are TLS.
    """

    daemon_threads = True
    allow_reuse_address = True

    def __init__(
        self,
        address: tuple[str, int],
        runner: Runner,
        *,
        access_key: str | None,
        control: Control,
        context: ssl.SSLContext | None,
    ) -> None:
        # The host decides IPv4 or IPv6 (``::1`` from ``--listen [::1]:N``).
        self.address_family = socket.getaddrinfo(
            address[0], address[1], type=socket.SOCK_STREAM
        )[0][0]
        super().__init__(address, _Handler)
        self.runner = runner
        self.access_key = access_key
        self.control = control
        self.tls = context is not None
        if context is not None:
            self.socket = context.wrap_socket(
                self.socket, server_side=True, do_handshake_on_connect=False
            )
        self.closing = threading.Event()
        self._streams: dict[str, int] = {}
        self._streams_lock = threading.Lock()
        self.uploading = threading.Lock()  # one listing is expanded at a time
        self._connections = threading.BoundedSemaphore(CONNECTION_LIMIT)

    @property
    def url(self) -> str:
        """The URL to print, with ``?key=`` when there is an access key."""
        host, port = self.server_address[:2]
        host = str(host)
        if ":" in host:
            host = f"[{host}]"
        scheme = "https" if self.tls else "http"
        key = f"?key={quote(self.access_key)}" if self.access_key else ""
        return f"{scheme}://{host}:{port}/{key}"

    def reserve_stream(self, address: str) -> bool:
        """Count a new event stream, or refuse it if there are too many."""
        with self._streams_lock:
            if (
                sum(self._streams.values()) >= STREAM_LIMIT
                or self._streams.get(address, 0) >= STREAM_PER_ADDRESS_LIMIT
            ):
                return False
            self._streams[address] = self._streams.get(address, 0) + 1
            return True

    def release_stream(self, address: str) -> None:
        """Uncount an event stream."""
        with self._streams_lock:
            left = self._streams[address] - 1
            if left:
                self._streams[address] = left
            else:
                del self._streams[address]

    @override
    def process_request(self, request: Any, client_address: Any) -> None:
        if not self._connections.acquire(blocking=False):
            super().shutdown_request(request)  # full: hang up unanswered
            return
        # If this fails the base class calls shutdown_request, which
        # releases the slot; do not release it again here.
        super().process_request(request, client_address)

    @override
    def shutdown_request(self, request: Any) -> None:
        try:
            super().shutdown_request(request)
        finally:
            self._connections.release()

    @override
    def shutdown(self) -> None:
        """Stop serving and tell open streams to finish."""
        self.closing.set()
        super().shutdown()

    @override
    def handle_error(self, request: Any, client_address: Any) -> None:
        # A client going away or failing TLS is not worth a message.
        error = sys.exc_info()[1]
        if isinstance(error, ConnectionError | ssl.SSLError | TimeoutError):
            return
        print(  # noqa: T201
            f"panel server: {client_address[0]}: {error!r}", file=sys.stderr
        )


class _Handler(BaseHTTPRequestHandler):
    server: PanelServer
    timeout = _SOCKET_TIMEOUT

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        self._cookies_out: list[str] = []
        self._client: str | None = None
        self._timer: threading.Timer | None = None
        super().__init__(*args, **kwargs)

    @override
    def setup(self) -> None:
        super().setup()
        # One deadline covers the handshake, request line and headers, so a
        # client cannot hold a thread by sending a byte at a time.
        self._deadline(HEADER_SECONDS)
        if isinstance(self.request, ssl.SSLSocket):
            self.request.do_handshake()

    def _deadline(self, seconds: float) -> None:
        self._cancel_deadline()
        self._timer = threading.Timer(seconds, self._hang_up)
        self._timer.daemon = True
        self._timer.start()

    def _cancel_deadline(self) -> None:
        if self._timer is not None:
            self._timer.cancel()
            self._timer = None

    def _hang_up(self) -> None:
        with contextlib.suppress(OSError):
            self.request.shutdown(socket.SHUT_RDWR)

    @override
    def parse_request(self) -> bool:
        try:
            return super().parse_request()
        finally:
            self._cancel_deadline()

    @override
    def finish(self) -> None:
        self._cancel_deadline()
        super().finish()

    @override
    def log_message(self, format: str, *args: Any) -> None:
        pass

    @override
    def log_error(self, format: str, *args: Any) -> None:
        super().log_message(format, *args)

    @override
    def end_headers(self) -> None:
        for cookie in self._cookies_out:
            self.send_header("Set-Cookie", cookie)
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Cache-Control", "no-store")
        super().end_headers()

    # ------------------------------------------------ helpers

    def _text(self, status: HTTPStatus, message: str = "") -> None:
        body = (message or status.phrase).encode() + b"\n"
        self.send_response(status)
        self.send_header("Content-Type", "text/plain; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def _no_content(self) -> None:
        self.send_response(HTTPStatus.NO_CONTENT)
        self.end_headers()

    def _cookie(self, name: str, value: str) -> None:
        attrs = "; Path=/; HttpOnly; SameSite=Strict"
        if self.server.tls:
            attrs += "; Secure"
        self._cookies_out.append(f"{name}={value}{attrs}")

    def _cookie_in(self, name: str) -> str | None:
        jar: SimpleCookie = SimpleCookie()
        try:
            jar.load(self.headers.get("Cookie", ""))
        except Exception:
            return None
        morsel = jar.get(name)
        return morsel.value if morsel else None

    def _authorised(self, query: dict[str, list[str]]) -> bool:
        wanted = self.server.access_key
        if wanted is None:
            return True
        for given, from_query in (
            (
                unquote(c) if (c := self._cookie_in(_KEY_COOKIE)) else None,
                False,
            ),
            (next(iter(query.get("key", [])), None), True),
        ):
            if given is not None and hmac.compare_digest(
                given.encode(), wanted.encode()
            ):
                if from_query:
                    self._cookie(_KEY_COOKIE, quote(wanted, safe=""))
                return True
        return False

    def _identify(self, *, issue: bool) -> None:
        """Set ``self._client`` from the cookie; GETs issue a new one."""
        given = self._cookie_in(_CLIENT_COOKIE)
        if given is not None and _TOKEN.fullmatch(given):
            self._client = given
        elif issue:
            self._client = secrets.token_urlsafe(24)
            self._cookie(_CLIENT_COOKIE, self._client)

    def _body(self, limit: int) -> bytes | None:
        """Read the request body, or answer 411/400/413 and return `None`."""
        length = self._body_length(limit)
        if length is None:
            return None
        body = self._read_body(length)
        if body is None:
            self._text(HTTPStatus.BAD_REQUEST, "body was cut short")
        return body

    def _body_length(self, limit: int) -> int | None:
        """Return the body's length from its headers, or answer 411/400/413
        (and drain some of an over-limit body) and return `None`.
        """
        raw = self.headers.get("Content-Length")
        if raw is None:
            self._text(HTTPStatus.LENGTH_REQUIRED, "Content-Length required")
            return None
        if not re.fullmatch(r"[0-9]{1,12}", raw):
            self._text(HTTPStatus.BAD_REQUEST, "bad Content-Length")
            return None
        length = int(raw)
        if length > limit:
            self.close_connection = True
            self._text(
                HTTPStatus.REQUEST_ENTITY_TOO_LARGE,
                f"body over the {limit} byte limit",
            )
            # Then read some of what is coming, so a client still sending
            # sees the answer rather than a reset connection.
            self._deadline(BODY_SECONDS)
            try:
                self._drain(length)
            finally:
                self._cancel_deadline()
            return None
        return length

    def _read_body(self, length: int) -> bytes | None:
        """Read ``length`` bytes of body, or `None` (and close the
        connection) if the deadline cut it short; answers nothing.
        """
        self._deadline(BODY_SECONDS)
        try:
            body = self.rfile.read(length)
        finally:
            self._cancel_deadline()
        if len(body) != length:
            self.close_connection = True
            return None
        return body

    def _drain(self, length: int) -> None:
        left = min(length, _DRAIN_LIMIT)
        while left > 0:
            chunk = self.rfile.read(min(left, 65536))
            if not chunk:
                return
            left -= len(chunk)

    # ------------------------------------------------ routing

    def do_GET(self) -> None:
        """Serve pages, the event stream, the punched tape and the scope's
        dots.
        """
        url = urlsplit(self.path)
        query = parse_qs(url.query)
        if not self._authorised(query):
            self._text(HTTPStatus.FORBIDDEN, "access key required")
            return
        self._identify(issue=True)
        path = url.path
        if path == "/":
            self._static("index.html")
        elif path.startswith("/static/"):
            self._static(unquote(path.removeprefix("/static/")))
        elif path == "/events":
            self._events()
        elif path == "/punch":
            self._punch()
        elif path == "/scope":
            self._scope(query)
        else:
            self._text(HTTPStatus.NOT_FOUND)

    def do_POST(self) -> None:
        """Take operator actions, uploads and control."""
        url = urlsplit(self.path)
        if not self._authorised(parse_qs(url.query)):
            self._text(HTTPStatus.FORBIDDEN, "access key required")
            return
        self._identify(issue=False)
        control = self.server.control
        client = self._client
        if url.path == "/take-control":
            if client is None:
                self._text(HTTPStatus.FORBIDDEN, "load the page first")
            elif control.take(client):
                self._no_content()
            else:
                self._text(HTTPStatus.CONFLICT, "someone else is operating")
        elif url.path in ("/action", "/reader"):
            if client is None or not control.is_operator(client):
                self._text(
                    HTTPStatus.FORBIDDEN,
                    "someone else is operating the machine",
                )
            elif url.path == "/action":
                self._action(client)
            else:
                self._reader(client)
        else:
            self._text(HTTPStatus.NOT_FOUND)

    # ------------------------------------------------ routes

    def _static(self, name: str) -> None:
        folder = importlib.resources.files("r1_emulator.panel") / "static"
        # Only names the directory itself lists; user input is never joined.
        for entry in folder.iterdir():
            if entry.name == name and entry.is_file():
                body = entry.read_bytes()
                break
        else:
            self._text(HTTPStatus.NOT_FOUND)
            return
        suffix = name[name.rfind(".") :] if "." in name else ""
        self.send_response(HTTPStatus.OK)
        self.send_header(
            "Content-Type", _TYPES.get(suffix, "application/octet-stream")
        )
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _action(self, client: str) -> None:
        body = self._body(ACTION_LIMIT)
        if body is None:
            return
        try:
            action = parse_action(json.loads(body))
        except (ValueError, RecursionError) as exc:  # JSONDecodeError too
            self._text(HTTPStatus.BAD_REQUEST, str(exc))
            return
        self.server.control.note_action(client)
        try:
            self.server.runner.submit(action)
        except QueueFull as exc:
            self._text(HTTPStatus.SERVICE_UNAVAILABLE, str(exc))
            return
        self._no_content()

    def _reader(self, client: str) -> None:
        # A body refused by its headers alone is answered before the lock
        # is taken; it is never held in memory.
        length = self._body_length(READER_LIMIT)
        if length is None:
            return
        # Take the lock before reading the body, so that only one upload
        # at a time is held in memory.
        if not self.server.uploading.acquire(blocking=False):
            self.close_connection = True  # its body is left unread
            self._text(
                HTTPStatus.SERVICE_UNAVAILABLE, "another upload is busy"
            )
            return
        # Answer only once the lock is released, so that a client sending
        # its next upload as soon as it has the answer never finds it busy.
        refusal: tuple[HTTPStatus, str] | None = None
        try:
            body = self._read_body(length)
            if body is None:
                refusal = (HTTPStatus.BAD_REQUEST, "body was cut short")
            else:
                try:
                    frames = tape_from_listing(body.decode())
                    self.server.runner.place_tape(frames)
                except ValueError as exc:  # UnicodeDecodeError too
                    refusal = (HTTPStatus.BAD_REQUEST, str(exc))
                except QueueFull as exc:
                    refusal = (HTTPStatus.REQUEST_ENTITY_TOO_LARGE, str(exc))
        finally:
            self.server.uploading.release()
        if refusal is not None:
            self._text(*refusal)
            return
        self.server.control.note_action(client)
        self._no_content()

    def _punch(self) -> None:
        body = self.server.runner.punched()
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", "application/octet-stream")
        self.send_header(
            "Content-Disposition", 'attachment; filename="punched.tape"'
        )
        self.send_header("Content-Length", str(len(body)))
        # The page sends this back with tear_punch, so that only the frames
        # it downloaded are thrown away.
        self.send_header("X-Punch-Frames", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _scope(self, query: dict[str, list[str]]) -> None:
        """Send the scope face's dots from ``from`` on, if ``generation``
        is the current one, or all of them (`Runner.scope_dots`).
        """
        try:
            generation = int(query.get("generation", ["0"])[0])
            start = int(query.get("from", ["0"])[0])
        except ValueError:
            self._text(
                HTTPStatus.BAD_REQUEST, "generation and from are numbers"
            )
            return
        generation, start, dots, stamps = self.server.runner.scope_dots(
            generation, start
        )
        reply: dict[str, object] = {
            "generation": generation,
            "from": start,
            "dots": dots,
        }
        if stamps is not None:
            reply["stamps"] = [round(t, 6) for t in stamps]
        body = json.dumps(reply, separators=(",", ":")).encode()
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", "application/json")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _events(self) -> None:
        server = self.server
        client = self._client
        assert client is not None  # noqa: S101 GETs always have one
        address = self.client_address[0]
        if not server.reserve_stream(address):
            self._text(HTTPStatus.SERVICE_UNAVAILABLE, "too many viewers")
            return
        server.control.stream_opened(client)
        try:
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", "text/event-stream")
            self.end_headers()
            self.close_connection = True
            self._stream(client)
        except OSError:
            pass  # the client went away
        finally:
            server.control.stream_closed(client)
            server.release_stream(address)

    def _stream(self, client: str) -> None:
        server = self.server
        control = server.control
        version = 0
        sent: tuple[bool, bool] | None = None
        last_write = time.monotonic()
        while not server.closing.is_set():
            # The snapshot is encoded once for every stream; this stream's
            # own two keys are spliced in before its closing brace.
            new, data = server.runner.state.wait_for_encoded(
                version, _POLL_SECONDS
            )
            who = (control.is_operator(client), control.is_free())
            if new > version or who != sent:
                version = new
                sent = who
                own = json.dumps(
                    {
                        "you": "operator" if who[0] else "watcher",
                        "control_free": who[1],
                    },
                    separators=(",", ":"),
                ).encode()
                comma = b"," if data != b"{}" else b""
                self.wfile.write(
                    b"event: state\ndata: "
                    + data[:-1]
                    + comma
                    + own[1:]
                    + b"\n\n"
                )
                self.wfile.flush()
                last_write = time.monotonic()
            elif time.monotonic() - last_write >= HEARTBEAT_SECONDS:
                self.wfile.write(b": keep-alive\n\n")
                self.wfile.flush()
                last_write = time.monotonic()
            elif self._peer_gone():
                return

    def _peer_gone(self) -> bool:
        """Whether the client closed its end (plain sockets only)."""
        sock = self.request
        if isinstance(sock, ssl.SSLSocket):
            return False  # found out when a write fails
        try:
            ready, _, _ = select.select([sock], [], [], 0)
            return bool(ready) and sock.recv(1, socket.MSG_PEEK) == b""
        except OSError:
            return True


def tape_from_listing(text: str) -> list[int]:
    """Build a self-loading tape from ``.oct`` text, as ``r1 run`` does.

    Raises
    ------
    ValueError
        If the listing is malformed, empty, or spans more than memory.
    """
    words = octfile.parse(text)
    if not words:
        raise ValueError("the listing has no words")
    if min(words) < 0 or max(words) >= MEMORY_SIZE:
        raise ValueError("a listing address is outside memory")
    origin, block = octfile.contiguous(words)
    return self_loading_tape(origin, block, block[-1])


def serve(
    runner: Runner,
    host: str,
    port: int,
    *,
    certfile: str | None = None,
    keyfile: str | None = None,
    access_key: str | None = None,
    clock: Callable[[], float] = time.monotonic,
) -> PanelServer:
    """Bind a panel server; the caller runs ``serve_forever`` on it.

    Parameters
    ----------
    runner
        The runner that owns the machine.
    host, port
        Where to listen; port 0 picks a free one.
    certfile, keyfile
        PEM files to serve HTTPS, both or neither.
    access_key
        If set, requests must carry it as ``?key=`` or in the ``r1key``
        cookie; if `None`, access is open.
    clock
        Monotonic seconds for the operator's idle time.

    Returns
    -------
    PanelServer
        The bound server; ``.url`` is the address to print.
    """
    context = None
    if certfile is not None or keyfile is not None:
        if certfile is None or keyfile is None:
            raise ValueError("give both certfile and keyfile, or neither")
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.load_cert_chain(certfile, keyfile)
    return PanelServer(
        (host, port),
        runner,
        access_key=access_key,
        control=Control(clock),
        context=context,
    )
