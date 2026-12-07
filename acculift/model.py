"""Deterministic virtual router lift. No GPIO, serial, relays or hardware drivers."""

from dataclasses import asdict, dataclass, field, replace
import json
import math


@dataclass(frozen=True)
class Settings:
    travel_mm: float = 100.0
    max_speed_mm_s: float = 20.0
    home_speed_mm_s: float = 10.0
    probe_speed_mm_s: float = 2.0
    skew_tolerance_mm: float = 0.5
    probe_contact_mm: float = 30.0
    plate_thickness_mm: float = 2.0

    def __post_init__(self):
        values = asdict(self)
        if any(isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v)
               for v in values.values()):
            raise ValueError("Settings must be finite numbers.")
        if not 10 <= self.travel_mm <= 500:
            raise ValueError("Travel must be between 10 and 500 mm.")
        if not 0.1 <= self.max_speed_mm_s <= 100:
            raise ValueError("Maximum speed must be between 0.1 and 100 mm/s.")
        if not 0.1 <= self.home_speed_mm_s <= self.max_speed_mm_s:
            raise ValueError("Homing speed must be positive and at most maximum speed.")
        if not 0.1 <= self.probe_speed_mm_s <= self.max_speed_mm_s:
            raise ValueError("Probe speed must be positive and at most maximum speed.")
        if not 0.01 <= self.skew_tolerance_mm <= 5:
            raise ValueError("Skew tolerance must be between 0.01 and 5 mm.")
        if not 0 < self.plate_thickness_mm <= self.probe_contact_mm < self.travel_mm:
            raise ValueError("Require 0 < plate thickness ≤ probe contact < travel.")


@dataclass
class Lift:
    settings: Settings = field(default_factory=Settings)
    motor_a_mm: float = 20.0
    motor_b_mm: float = 20.0
    zero_mm: float = 0.0
    homed: bool = False
    mode: str = "IDLE"
    target_mm: float | None = None
    speed_mm_s: float = 5.0
    sim_time: float = 0.0
    router_on: bool = False
    dust_manual: bool = False
    dust_deadline: float | None = None
    estop_pressed: bool = False
    fault: str | None = None
    stall_motor_b: bool = False
    lower_sensor: str = "Auto"
    upper_sensor: str = "Auto"
    probe_sensor: str = "Auto"
    presets: dict[str, float] = field(default_factory=lambda: {
        "Flush": 0.0, "6 mm": 6.0, "1/4 inch": 6.35, "1/2 inch": 12.7,
    })
    events: list[dict] = field(default_factory=list)

    @property
    def height_mm(self):
        return (self.motor_a_mm + self.motor_b_mm) / 2

    @property
    def relative_mm(self):
        return self.height_mm - self.zero_mm

    @property
    def skew_mm(self):
        return abs(self.motor_a_mm - self.motor_b_mm)

    @property
    def moving(self):
        return self.mode in {"MOVING", "HOMING", "PROBING"}

    @property
    def dust_on(self):
        return not self.estop_pressed and self.mode != "ESTOP" and (
            self.router_on or self.dust_manual or self.dust_remaining > 0)

    @property
    def dust_remaining(self):
        remaining = (self.dust_deadline or 0.0) - self.sim_time
        return remaining if remaining > 1e-8 else 0.0

    @property
    def temperature_c(self):
        return 21.4 + 0.6 * math.sin(self.sim_time / 60)

    @property
    def humidity_pct(self):
        return 42.0 + 2 * math.sin(self.sim_time / 90)

    def log(self, event):
        self.events.append({"time_s": round(self.sim_time, 3), "event": event})
        self.events[:] = self.events[-200:]

    def limit_active(self, end):
        sensor = self.lower_sensor if end == "lower" else self.upper_sensor
        if sensor != "Auto":
            return sensor == "Stuck closed"
        if end == "lower":
            return min(self.motor_a_mm, self.motor_b_mm) <= 1e-8
        return max(self.motor_a_mm, self.motor_b_mm) >= self.settings.travel_mm - 1e-8

    def _ready(self, require_home=True):
        if self.estop_pressed or self.mode == "ESTOP":
            raise ValueError("Release E-stop and reset first.")
        if self.fault:
            raise ValueError("Repair the simulated fault, then reset.")
        if self.moving:
            raise ValueError("Stop the current movement first.")
        if self.router_on:
            raise ValueError("Stop the router before moving or calibrating.")
        if require_home and not self.homed:
            raise ValueError("Home the lift first.")

    def _start(self, target, mode):
        self.target_mm = target
        self.mode = mode
        self.log(f"{mode.title()} to machine {target:.3f} mm")

    def move_to(self, relative_mm):
        self._ready()
        target = relative_mm + self.zero_mm
        if not math.isfinite(target) or not 0 <= target <= self.settings.travel_mm:
            raise ValueError("Target is outside machine travel after applying the zero reference.")
        if abs(target - self.height_mm) < 1e-8:
            return
        self._start(target, "MOVING")

    def jog(self, delta_mm):
        self.move_to(self.relative_mm + delta_mm)

    def set_zero(self):
        self._ready()
        self.zero_mm = self.height_mm
        self.log("Work zero set at current height")

    def home(self):
        self._ready(require_home=False)
        self.homed = False
        self._start(0.0, "HOMING")

    def probe(self):
        self._ready()
        if self.probe_sensor == "Stuck closed":
            self.trip("Probe already triggered before search")
            return
        if self.height_mm >= self.settings.probe_contact_mm:
            raise ValueError("Lower the lift below the simulated probe contact height first.")
        self._start(self.settings.travel_mm, "PROBING")

    def stop(self):
        if self.moving:
            if self.mode == "HOMING":
                self.homed = False
            self.mode = "IDLE"
            self.target_mm = None
            self.log("Movement stopped")

    def set_router(self, enabled):
        if enabled:
            self._ready()
            self.router_on = True
            self.dust_deadline = None
            self.log("Simulated router and dust ON")
        elif self.router_on:
            self.router_on = False
            self.dust_deadline = self.sim_time + 20.0
            self.log("Simulated router OFF; dust purge 20 s")

    def set_dust_manual(self, enabled):
        if enabled and (self.estop_pressed or self.mode in {"ESTOP", "FAULT"}):
            raise ValueError("Reset before starting dust collection.")
        self.dust_manual = bool(enabled)
        self.log(f"Manual dust hold {'ON' if enabled else 'OFF'}")

    def trip(self, reason):
        self.set_router(False)
        self.dust_manual = False
        self.mode = "FAULT"
        self.fault = reason
        self.homed = False
        self.target_mm = None
        self.log(f"FAULT: {reason}")

    def emergency_stop(self):
        self.estop_pressed = True
        self.mode = "ESTOP"
        self.target_mm = None
        self.router_on = self.dust_manual = False
        self.dust_deadline = None
        self.homed = False
        self.log("E-STOP: all simulated outputs OFF")

    def release_estop(self):
        self.estop_pressed = False
        self.log("E-stop released; reset required")

    def reset(self):
        if self.estop_pressed:
            raise ValueError("Release E-stop before reset.")
        if self.moving or self.router_on:
            raise ValueError("Stop movement and router before reset.")
        if (self.stall_motor_b or self.skew_mm > self.settings.skew_tolerance_mm
                or any(s != "Auto" for s in (self.lower_sensor, self.upper_sensor, self.probe_sensor))):
            raise ValueError("Clear injected failures and repair motor alignment before reset.")
        self.mode = "IDLE"
        self.fault = None
        self.target_mm = None
        self.log("Reset complete; home if position reference was lost")

    def inject(self, failure):
        if failure == "Motor B stall":
            self.stall_motor_b = True
        elif failure == "Motor B offset":
            delta = self.settings.skew_tolerance_mm + 0.1
            self.motor_b_mm = (self.motor_a_mm + delta if self.motor_a_mm + delta <= self.settings.travel_mm
                               else self.motor_a_mm - delta)
            if self.mode != "ESTOP":
                self.trip("Dual motor synchronization error")
        elif failure in {"Lower stuck open", "Lower stuck closed"}:
            self.lower_sensor = "Stuck open" if failure.endswith("open") else "Stuck closed"
        elif failure in {"Upper stuck open", "Upper stuck closed"}:
            self.upper_sensor = "Stuck open" if failure.endswith("open") else "Stuck closed"
        elif failure in {"Probe stuck open", "Probe stuck closed"}:
            self.probe_sensor = "Stuck open" if failure.endswith("open") else "Stuck closed"
        else:
            raise ValueError("Unknown simulated failure.")
        self.log(f"Injected: {failure}")

    def repair(self):
        if self.moving or self.router_on:
            raise ValueError("Stop movement and router before virtual repair.")
        self.motor_b_mm = self.motor_a_mm
        self.stall_motor_b = False
        self.lower_sensor = self.upper_sensor = self.probe_sensor = "Auto"
        self.homed = False
        self.log("Virtual repair: sensors restored, motors aligned; reset and home")

    def tick(self, dt):
        if not math.isfinite(dt) or not 0 <= dt <= 3600:
            raise ValueError("Time advance must be between 0 and 3600 seconds.")
        # Small deterministic steps catch skew and contacts even with large manual advances.
        remaining = dt
        while remaining > 1e-9:
            step = min(remaining, 0.02)
            self.sim_time += step
            remaining -= step
            if not self.moving:
                continue
            if self.skew_mm > self.settings.skew_tolerance_mm:
                self.trip("Dual motor synchronization error")
                continue
            direction = 1 if self.target_mm > self.height_mm else -1
            end = "upper" if direction > 0 else "lower"
            at_target = abs(self.target_mm - self.height_mm) < 1e-8
            if self.limit_active(end) and not at_target:
                self.trip(f"Unexpected {end} limit switch")
                continue
            speed = {"HOMING": self.settings.home_speed_mm_s,
                     "PROBING": self.settings.probe_speed_mm_s}.get(self.mode, self.speed_mm_s)
            speed = min(speed, self.settings.max_speed_mm_s)
            distance = min(speed * step, abs(self.target_mm - self.height_mm))
            if self.mode == "PROBING" and self.probe_sensor == "Auto":
                distance = min(distance, max(0, self.settings.probe_contact_mm - self.height_mm))
            self.motor_a_mm = min(self.settings.travel_mm, max(0, self.motor_a_mm + direction * distance))
            if not self.stall_motor_b:
                self.motor_b_mm = min(self.settings.travel_mm, max(0, self.motor_b_mm + direction * distance))
            if self.skew_mm > self.settings.skew_tolerance_mm:
                self.trip("Dual motor synchronization error")
                continue
            if (self.mode == "PROBING" and self.probe_sensor == "Auto"
                    and self.height_mm >= self.settings.probe_contact_mm - 1e-8):
                self.zero_mm = self.height_mm - self.settings.plate_thickness_mm
                self.log("Probe contact; work zero = contact minus plate thickness")
                self.stop()
            elif abs(self.target_mm - self.height_mm) < 1e-8:
                mode = self.mode
                if mode == "HOMING":
                    if not self.limit_active("lower"):
                        self.trip("Lower limit failed during homing; virtual hard stop reached")
                        continue
                    self.log("Homing complete at lower machine limit; work zero retained")
                elif mode == "PROBING":
                    self.trip("Probe contact not detected before upper travel boundary")
                    continue
                elif ((self.height_mm <= 1e-8 and not self.limit_active("lower")) or
                      (self.height_mm >= self.settings.travel_mm - 1e-8 and not self.limit_active("upper"))):
                    self.trip("Limit switch failed at virtual hard stop")
                    continue
                self.stop()
                if mode == "HOMING":
                    self.homed = True

    def save_preset(self, name, relative_mm):
        name = name.strip()
        if not name or len(name) > 60 or not math.isfinite(relative_mm):
            raise ValueError("Use a name of 1–60 characters and a finite height.")
        if not -self.settings.travel_mm <= relative_mm <= self.settings.travel_mm:
            raise ValueError("Preset height exceeds the simulated travel range.")
        if len(self.presets) >= 50 and name not in self.presets:
            raise ValueError("Maximum 50 presets.")
        self.presets[name] = relative_mm
        self.log(f"Preset saved: {name}")

    def apply_settings(self, settings):
        self._ready(require_home=False)
        if max(self.motor_a_mm, self.motor_b_mm) > settings.travel_mm:
            raise ValueError("New travel would exclude the current motor position.")
        self.settings = settings
        self.speed_mm_s = min(self.speed_mm_s, settings.max_speed_mm_s)
        self.homed = False
        self.log("Settings applied; rehome required")

    def export_config(self):
        return json.dumps({"schema_version": 1, "settings": asdict(self.settings),
                           "presets_mm": self.presets}, indent=2, allow_nan=False)

    def import_config(self, text):
        try:
            data = json.loads(text)
            if data["schema_version"] != 1:
                raise ValueError("Unsupported configuration version.")
            settings = Settings(**data["settings"])
            presets = data["presets_mm"]
            if not isinstance(presets, dict) or not 1 <= len(presets) <= 50:
                raise ValueError("Configuration needs 1–50 presets.")
            candidate = replace(self, settings=settings, presets={}, events=[])
            for name, value in presets.items():
                if not isinstance(name, str) or isinstance(value, bool) or not isinstance(value, (int, float)):
                    raise ValueError("Invalid preset entry.")
                candidate.save_preset(name, value)
        except (KeyError, TypeError, json.JSONDecodeError) as exc:
            raise ValueError("Invalid AccuLift configuration file.") from exc
        self.apply_settings(settings)
        self.presets = candidate.presets
        self.log("Configuration imported")
