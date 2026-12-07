from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from acculift.hmi import dispatch, snapshot
from acculift.model import Lift
from acculift.units import UNITS


@pytest.fixture
def lift():
    machine = Lift()
    dispatch(machine, {"action": "home"}, UNITS[0])
    machine.tick(3)
    return machine


def test_touchscreen_command_workflow(lift):
    dispatch(lift, {"action": "move", "value": "12.7"}, UNITS[0])
    lift.tick(3)
    dispatch(lift, {"action": "zero"}, UNITS[0])
    assert lift.relative_mm == pytest.approx(0)
    dispatch(lift, {"action": "jog", "value": "1/4"}, UNITS[2])
    lift.tick(2)
    assert lift.relative_mm == pytest.approx(6.35)
    dispatch(lift, {"action": "go_zero"}, UNITS[0])
    lift.tick(2)
    assert lift.relative_mm == pytest.approx(0)
    dispatch(lift, {"action": "router_start"}, UNITS[0])
    assert lift.router_on and lift.dust_on
    with pytest.raises(ValueError):
        dispatch(lift, {"action": "jog", "value": "1"}, UNITS[0])
    dispatch(lift, {"action": "router_stop"}, UNITS[0])
    assert lift.dust_on
    lift.tick(20)
    assert not lift.dust_on
    dispatch(lift, {"action": "estop"}, UNITS[0])
    dispatch(lift, {"action": "release"}, UNITS[0])
    dispatch(lift, {"action": "reset"}, UNITS[0])
    assert lift.mode == "IDLE" and not lift.homed


def test_touchscreen_presets_and_bad_input(lift):
    dispatch(lift, {"action": "preset_save", "name": "Cut", "value": "1/2"}, UNITS[2])
    dispatch(lift, {"action": "preset_recall", "value": "Cut"}, UNITS[0])
    lift.tick(3)
    assert lift.height_mm == pytest.approx(12.7)
    dispatch(lift, {"action": "preset_save", "name": "Cut", "value": "9.5"}, UNITS[0])
    assert lift.presets["Cut"] == 9.5
    dispatch(lift, {"action": "preset_delete", "value": "Cut"}, UNITS[0])
    assert "Cut" not in lift.presets
    for command in ({"action": "move", "value": "bad"}, {"action": "execute"},
                    {"action": "speed", "value": "nan"}, {"action": "speed", "value": "9999"},
                    {"action": "advance", "value": 999}, {"action": "settings", "value": []}):
        with pytest.raises(ValueError):
            dispatch(lift, command, UNITS[0])


def test_snapshot_has_authoritative_motor_and_stop_state(lift):
    dispatch(lift, {"action": "move", "value": "80"}, UNITS[0])
    lift.tick(1)
    state = snapshot(lift, UNITS[2], epoch=3)
    assert state["a"] == lift.motor_a_mm
    assert state["target"] == 80 and state["moving"]
    assert state["fractional"] and state["epoch"] == 3
    dispatch(lift, {"action": "estop"}, UNITS[0])
    state = snapshot(lift, UNITS[0])
    assert state["mode"] == "ESTOP" and not state["moving"]
    assert not state["router"] and not state["dust"]


def test_streamlit_sidebar_and_component_smoke():
    at = AppTest.from_file(Path(__file__).resolve().parents[1] / "app.py", default_timeout=15).run()
    assert not at.exception
    at.toggle(key="realtime").set_value(False).run()
    next(b for b in at.button if b.label == "Advance 20 s").click().run()
    assert at.session_state.lift.sim_time >= 20
    next(s for s in at.selectbox if s.label == "Inject a virtual failure").select("Motor B offset").run()
    next(b for b in at.button if b.label == "Inject failure").click().run()
    assert at.session_state.lift.fault
    next(b for b in at.button if b.label == "Repair sensors & motors").click().run()
    assert at.session_state.lift.skew_mm == 0
    at.selectbox(key="units").select(UNITS[2]).run()
    assert not at.exception
    assert any("800 × 480" in x.value for x in at.markdown)
    assert any("SIMULATION ONLY" in x.value for x in at.caption)
