"""Console toggles that force the SL, IL, ML and TL lights (BMO IX-6, XII-3)."""

from r1_emulator.cpu import (
    IL,
    ML,
    ML_REPEAT,
    SL,
    TL,
    Halt,
    Machine,
    Switch,
    light,
)
from r1_emulator.word import from_octal

HALT = "01 00000 00 4000 00000"


def test_toggle_up_lights_and_holds() -> None:
    m = Machine()
    m.set_toggle(SL, 3, Switch.UP)
    assert m.light_on(SL, light(3))
    m.turn_off(SL, light(3))
    assert m.light_on(SL, light(3))
    m.set_lights(SL, 0)
    assert m.light_on(SL, light(3))
    assert m.toggle(SL, 3) is Switch.UP


def test_toggle_down_holds_off() -> None:
    m = Machine()
    m.set_toggle(ML, 2, Switch.DOWN)
    m.turn_on(ML, ML_REPEAT)
    assert not m.light_on(ML, ML_REPEAT)
    assert m.toggle(ML, 2) is Switch.DOWN


def test_forced_bit_survives_program_turn_on_and_store() -> None:
    m = Machine()
    m.set_toggle(ML, 1, Switch.DOWN)
    m.set_toggle(TL, 5, Switch.UP)
    # Lights 1 and 4 only: ML light 3 is the trap light and would trap.
    m.mem[0o200] = from_octal("00 00000 00 0000 44000")
    m.mem[0o201] = from_octal("00 00000 00 0000 77777")
    m.load_words(
        0o100,
        [
            from_octal("01 21700 00 0000 00200"),  # CLA 200
            from_octal("01 20001 00 4000 77772"),  # STO into ML (OR path)
            from_octal("01 42007 00 0000 00201"),  # turn off all of TL
            from_octal(HALT),
        ],
    )
    m.start(0o100)
    assert m.run() is Halt.HTR
    assert m.lights(ML) == light(4)
    assert m.lights(TL) == light(5)


def test_neutral_returns_control() -> None:
    m = Machine()
    m.set_toggle(IL, 4, Switch.UP)
    m.set_toggle(IL, 4, Switch.NEUTRAL)
    assert m.light_on(IL, light(4))
    m.turn_off(IL, light(4))
    assert not m.light_on(IL, light(4))
    assert m.toggle(IL, 4) is Switch.NEUTRAL


def test_all_neutral_is_unchanged() -> None:
    m = Machine()
    m.set_lights(IL, 0o12345)
    assert m.lights(IL) == 0o12345
