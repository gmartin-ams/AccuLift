"""Validated command boundary and snapshots shared by the touchscreen and tests."""

from dataclasses import asdict
from pathlib import Path
import math

import streamlit.components.v2 as components

from .model import Lift, Settings
from .units import UNITS, parse_height

ASSETS = Path(__file__).parent / "ui"
touchscreen = components.component(
    "acculift.touchscreen",
    html=(ASSETS / "touchscreen.html").read_text(),
    css=(ASSETS / "touchscreen.css").read_text(),
    js=(ASSETS / "touchscreen.mjs").read_text(),
)


def dispatch(lift: Lift, payload: dict, unit: str):
    """Untrusted browser input can only invoke explicit simulation operations."""
    if not isinstance(payload, dict):
        raise ValueError("Invalid touchscreen command.")
    action = payload.get("action")
    value = payload.get("value")
    simple = {"home": lift.home, "probe": lift.probe, "zero": lift.set_zero,
              "go_zero": lambda: lift.move_to(0.0), "stop": lift.stop,
              "router_start": lambda: lift.set_router(True), "router_stop": lambda: lift.set_router(False),
              "dust": lambda: lift.set_dust_manual(not lift.dust_manual),
              "estop": lift.emergency_stop, "release": lift.release_estop,
              "reset": lift.reset, "repair": lift.repair}
    if action in simple:
        simple[action]()
    elif action in {"move", "jog"}:
        mm = parse_height(str(value), unit)
        (lift.move_to if action == "move" else lift.jog)(mm)
    elif action == "speed":
        if lift.moving:
            raise ValueError("Stop motion before changing speed.")
        speed = float(value)
        if not math.isfinite(speed) or not 0.1 <= speed <= lift.settings.max_speed_mm_s:
            raise ValueError("Speed must be within the configured range.")
        lift.speed_mm_s = speed
    elif action == "preset_save":
        lift.save_preset(str(payload.get("name", "")), parse_height(str(value), unit))
    elif action in {"preset_recall", "preset_delete"}:
        if value not in lift.presets:
            raise ValueError("Select an existing preset.")
        if action == "preset_recall":
            lift.move_to(lift.presets[value])
        else:
            del lift.presets[value]
            lift.log(f"Preset deleted: {value}")
    elif action == "capture":
        lift.save_preset(str(payload.get("name", "Captured height")), lift.relative_mm)
    elif action == "settings":
        if not isinstance(value, dict):
            raise ValueError("Invalid machine settings.")
        lift.apply_settings(Settings(**value))
    elif action == "inject":
        lift.inject(value)
    elif action == "advance":
        if value not in (1.0, 20.0):
            raise ValueError("Use a 1-second or 20-second time advance.")
        lift.tick(value)
    elif action == "import":
        lift.import_config(value)
    else:
        raise ValueError("Unknown touchscreen command.")


def snapshot(lift: Lift, unit: str, *, live=True, epoch=0, notice="", error=False):
    return {
        "a": lift.motor_a_mm, "b": lift.motor_b_mm, "zero": lift.zero_mm,
        "mode": lift.mode, "homed": lift.homed, "fault": lift.fault,
        "estop": lift.estop_pressed, "moving": lift.moving, "target": lift.target_mm,
        "router": lift.router_on, "dust": lift.dust_on, "dust_hold": lift.dust_manual,
        "dust_remaining": lift.dust_remaining, "skew": lift.skew_mm,
        "lower": lift.limit_active("lower"), "upper": lift.limit_active("upper"),
        "temperature": lift.temperature_c, "humidity": lift.humidity_pct,
        "time": lift.sim_time, "settings": asdict(lift.settings),
        "presets": lift.presets, "unit": unit, "metric": unit == UNITS[0],
        "fractional": unit == UNITS[2], "speed": lift.speed_mm_s,
        "live": bool(live), "epoch": epoch, "notice": notice, "error": error,
    }
