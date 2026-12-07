from dataclasses import replace
import json

import pytest

from acculift.model import Lift, Settings
from acculift.units import UNITS, format_height, from_mm, parse_height, to_mm


@pytest.fixture
def lift():
    machine = Lift()
    machine.home()
    machine.tick(3)
    assert machine.homed
    return machine


def test_requires_homing():
    m = Lift()
    for action in (lambda: m.move_to(10), m.set_zero, m.probe, lambda: m.set_router(True)):
        with pytest.raises(ValueError, match="Home"):
            action()


def test_motion_is_progressive_and_synchronized(lift):
    lift.move_to(10)
    lift.tick(0.4)
    assert lift.height_mm == pytest.approx(2)
    assert lift.moving
    assert lift.motor_a_mm == lift.motor_b_mm
    lift.tick(2)
    assert lift.height_mm == pytest.approx(10)
    assert lift.mode == "IDLE"


def test_zero_and_return(lift):
    lift.move_to(10)
    lift.tick(3)
    lift.set_zero()
    assert lift.relative_mm == 0
    lift.move_to(4)
    lift.tick(1)
    assert lift.height_mm == pytest.approx(14)
    lift.move_to(0)
    lift.tick(1)
    assert lift.height_mm == pytest.approx(10)


@pytest.mark.parametrize("height", [-0.01, 100.01, float("nan"), float("inf")])
def test_out_of_bounds_rejected(lift, height):
    with pytest.raises(ValueError):
        lift.move_to(height)
    assert not lift.moving


def test_work_zero_does_not_bypass_limits(lift):
    lift.zero_mm = 90
    with pytest.raises(ValueError):
        lift.move_to(11)


def test_normal_limits_and_retract(lift):
    assert lift.limit_active("lower")
    lift.move_to(100)
    lift.tick(21)
    assert lift.limit_active("upper")
    assert not lift.fault
    lift.move_to(99)
    lift.tick(1)
    assert not lift.limit_active("upper")


def test_homing_retains_work_zero_and_abort_invalidates_home(lift):
    lift.zero_mm = 12
    lift.move_to(0)
    lift.tick(3)
    lift.home()
    lift.tick(0.1)
    lift.stop()
    assert not lift.homed
    lift.home()
    lift.tick(5)
    assert lift.homed
    assert lift.height_mm == pytest.approx(0)
    assert lift.zero_mm == 12


def test_missing_home_switch_never_homes():
    m = Lift()
    m.inject("Lower stuck open")
    m.home()
    m.tick(5)
    assert m.mode == "FAULT"
    assert not m.homed
    assert m.motor_a_mm >= 0


def test_unexpected_limit_halts(lift):
    lift.inject("Upper stuck closed")
    lift.move_to(10)
    lift.tick(1)
    assert lift.mode == "FAULT"
    assert lift.height_mm == pytest.approx(0)


def test_missing_upper_switch_hard_boundary(lift):
    lift.inject("Upper stuck open")
    lift.move_to(100)
    lift.tick(25)
    assert lift.mode == "FAULT"
    assert lift.height_mm <= 100


def test_probe_contact_calibrates_plate(lift):
    lift.probe()
    lift.tick(4)
    assert lift.height_mm == pytest.approx(8)
    lift.tick(12)
    assert lift.height_mm == pytest.approx(30)
    assert lift.zero_mm == pytest.approx(28)
    assert lift.relative_mm == pytest.approx(2)
    assert lift.mode == "IDLE"
    lift.move_to(0)
    lift.tick(1)
    assert lift.height_mm == pytest.approx(28)


@pytest.mark.parametrize("failure", ["Probe stuck open", "Probe stuck closed"])
def test_probe_fault_does_not_change_zero(lift, failure):
    lift.zero_mm = 4
    lift.inject(failure)
    lift.probe()
    lift.tick(60)
    assert lift.mode == "FAULT"
    assert lift.zero_mm == 4


def test_motor_stall_fault_and_recovery(lift):
    lift.inject("Motor B stall")
    lift.move_to(50)
    lift.tick(1)
    assert lift.fault and "synchronization" in lift.fault
    frozen = lift.height_mm
    lift.tick(10)
    assert lift.height_mm == frozen
    with pytest.raises(ValueError):
        lift.reset()
    lift.repair()
    lift.reset()
    assert not lift.homed
    lift.home()
    lift.tick(5)
    assert lift.homed and lift.skew_mm == 0


def test_router_interlock_and_dust_deadline(lift):
    lift.set_router(True)
    assert lift.router_on and lift.dust_on
    with pytest.raises(ValueError):
        lift.move_to(10)
    with pytest.raises(ValueError):
        lift.probe()
    lift.set_router(False)
    lift.tick(19.99)
    assert lift.dust_on
    lift.tick(0.02)
    assert not lift.dust_on


def test_router_restart_cancels_old_delay(lift):
    lift.set_router(True)
    lift.set_router(False)
    lift.tick(10)
    lift.set_router(True)
    lift.tick(20)
    assert lift.dust_on
    lift.set_router(False)
    assert lift.dust_remaining == pytest.approx(20)


def test_manual_dust_hold(lift):
    lift.set_dust_manual(True)
    lift.tick(30)
    assert lift.dust_on
    lift.set_dust_manual(False)
    assert not lift.dust_on
    lift.set_router(True)
    lift.set_dust_manual(False)
    assert lift.dust_on


def test_estop_latches_and_does_not_resume(lift):
    lift.move_to(50)
    lift.tick(1)
    position = lift.height_mm
    lift.emergency_stop()
    lift.tick(30)
    assert lift.height_mm == position
    assert not lift.dust_on and not lift.router_on
    with pytest.raises(ValueError):
        lift.reset()
    lift.release_estop()
    with pytest.raises(ValueError):
        lift.home()
    lift.reset()
    assert lift.mode == "IDLE" and not lift.homed
    assert lift.target_mm is None


def test_estop_cuts_dust_purge(lift):
    lift.set_router(True)
    lift.set_router(False)
    lift.emergency_stop()
    assert not lift.dust_on
    assert lift.dust_remaining == 0


def test_offset_fault_stops_router_but_purges_dust(lift):
    lift.set_router(True)
    lift.inject("Motor B offset")
    assert lift.mode == "FAULT" and not lift.router_on
    assert lift.dust_on
    lift.tick(21)
    assert not lift.dust_on


def test_presets_and_config_roundtrip(lift):
    lift.save_preset("Test", 6.35)
    lift.save_preset("Test", 12.7)
    assert lift.presets["Test"] == 12.7
    lift.import_config(lift.export_config())
    assert lift.presets["Test"] == 12.7
    assert not lift.homed


@pytest.mark.parametrize("bad", ["{}", "[]", '{"schema_version":2}', "garbage"])
def test_bad_config_is_atomic(lift, bad):
    original = lift.export_config()
    with pytest.raises(ValueError):
        lift.import_config(bad)
    assert lift.export_config() == original


def test_invalid_presets_and_settings(lift):
    with pytest.raises(ValueError):
        lift.save_preset("", 1)
    with pytest.raises(ValueError):
        lift.save_preset("NaN", float("nan"))
    with pytest.raises(ValueError):
        Settings(max_speed_mm_s=1)
    with pytest.raises(ValueError):
        Settings(travel_mm=float("nan"))
    with pytest.raises(ValueError):
        Settings(plate_thickness_mm=-1)


def test_settings_bounds_and_rehoming(lift):
    lift.move_to(50)
    lift.tick(11)
    with pytest.raises(ValueError):
        lift.apply_settings(replace(lift.settings, travel_mm=40))
    lift.apply_settings(replace(lift.settings, max_speed_mm_s=30))
    assert not lift.homed


@pytest.mark.parametrize("text,expected", [("1/4", 6.35), ("1 1/2", 38.1), ("-1 1/4", -31.75), ("0.5", 12.7)])
def test_imperial_parser(text, expected):
    assert parse_height(text, UNITS[2]) == pytest.approx(expected)


@pytest.mark.parametrize("text", ["1/0", "nan", "inf", "", "1 2 3", "1 -1/4"])
def test_bad_input(text):
    with pytest.raises(ValueError):
        parse_height(text, UNITS[0])


def test_unit_conversion_and_fractional_rounding():
    assert to_mm(1, UNITS[1]) == 25.4
    assert from_mm(25.4, UNITS[1]) == 1
    assert format_height(6.35, UNITS[2]) == "1/4 in"
    assert format_height(38.1, UNITS[2]) == "1 1/2 in"
    assert format_height(-6.35, UNITS[2]) == "−1/4 in"
    assert format_height(25.4 - 0.01, UNITS[2]) == "1 in"


def test_instances_are_isolated(lift):
    other = Lift()
    lift.presets["Private"] = 5
    assert "Private" not in other.presets
    assert not other.homed
