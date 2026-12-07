"""Streamlit user interface for the AccuLift virtual machine."""

from dataclasses import asdict
import json
import time

import streamlit as st

from acculift.model import Lift, Settings
from acculift.units import UNITS, format_height, from_mm, parse_height, to_mm

st.set_page_config(page_title="AccuLift Pro 2.0 · Simulation", page_icon="↕", layout="wide")
st.markdown("""
<style>
 .block-container {padding-top:4rem; max-width:1450px;}
 [data-testid="stMetric"] {background:#13212f; border:1px solid #2b4052;
   border-radius:12px; padding:16px;}
 .sim-banner {background:#3b2b0d; color:#ffda85; border:1px solid #856221;
   border-radius:10px; padding:12px 18px; margin-bottom:20px; font-weight:600;}
 .eyebrow {color:#69d5ce; font-size:13px; letter-spacing:3px; font-weight:700;}
 [data-testid="stMetricValue"] {font-size:clamp(1rem, 2.4vw, 2.25rem);}
 .st-key-emergency button {background:#b8283b; border-color:#ef6270; color:white;}
</style>
""", unsafe_allow_html=True)

if "lift" not in st.session_state:
    st.session_state.lift = Lift()
    st.session_state.last_tick = time.monotonic()
    st.session_state.notice = "Start with Home lift to establish the machine reference."


def perform(action, *args):
    try:
        action(*args)
        st.session_state.notice = "Command accepted."
        st.session_state.notice_error = False
    except ValueError as exc:
        st.session_state.notice = str(exc)
        st.session_state.notice_error = True


def move_text(text, unit):
    st.session_state.lift.move_to(parse_height(text, unit))


def save_preset(name, text, unit):
    st.session_state.lift.save_preset(name, parse_height(text, unit))


def configure(values):
    st.session_state.lift.apply_settings(Settings(**values))


def import_file(uploaded):
    if uploaded is None:
        raise ValueError("Choose a configuration JSON file first.")
    if uploaded.size > 50_000:
        raise ValueError("Configuration must be smaller than 50 KB.")
    try:
        st.session_state.lift.import_config(uploaded.getvalue().decode("utf-8"))
        for key, value in asdict(st.session_state.lift.settings).items():
            st.session_state[f"setting_{key}"] = float(value)
    except UnicodeDecodeError as exc:
        raise ValueError("Configuration must be UTF-8 JSON.") from exc


def lift_diagram(lift):
    # SVG uses only internal numeric state, with an accessible description.
    top = 60 + (1 - lift.motor_a_mm / lift.settings.travel_mm) * 240
    top_b = 60 + (1 - lift.motor_b_mm / lift.settings.travel_mm) * 240
    return f"""<svg viewBox="0 0 520 370" role="img"
      aria-label="Simulated dual motor router lift, machine position {lift.height_mm:.2f} millimetres"
      xmlns="http://www.w3.org/2000/svg">
      <rect width="520" height="370" rx="18" fill="#101e2a"/>
      <path d="M100 55V315 M420 55V315" stroke="#425a6e" stroke-width="14"/>
      <path d="M100 55V315 M420 55V315" stroke="#91a8bb" stroke-width="3" stroke-dasharray="3 7"/>
      <path d="M80 45H440" stroke="#e5b65f" stroke-width="8"/>
      <text x="260" y="28" text-anchor="middle" fill="#cbd5df" font-size="13">UPPER TRAVEL LIMIT</text>
      <path d="M100 {top:.2f}L420 {top_b:.2f}" stroke="#65d6ca" stroke-width="18"/>
      <rect x="215" y="{(top+top_b)/2-36:.2f}" width="90" height="64" rx="12" fill="#2a6678"/>
      <path d="M260 {(top+top_b)/2-36:.2f}v-26" stroke="#dce9ef" stroke-width="8"/>
      <circle cx="100" cy="{top:.2f}" r="13" fill="#65d6ca"/>
      <circle cx="420" cy="{top_b:.2f}" r="13" fill="#65d6ca"/>
      <text x="100" y="345" text-anchor="middle" fill="#cbd5df" font-size="14">MOTOR A</text>
      <text x="420" y="345" text-anchor="middle" fill="#cbd5df" font-size="14">MOTOR B</text>
      <text x="260" y="365" text-anchor="middle" fill="#91a8bb" font-size="12">VIRTUAL MECHANISM · NO HARDWARE</text>
    </svg>"""


@st.fragment(run_every=0.2)
def dashboard():
    lift = st.session_state.lift
    now = time.monotonic()
    elapsed = min(max(0, now - st.session_state.last_tick), 0.5)
    st.session_state.last_tick = now
    if st.session_state.get("realtime", True):
        lift.tick(elapsed)

    st.markdown('<div class="eyebrow">PRECISION ROUTER LIFT · DIGITAL PROTOTYPE</div>', unsafe_allow_html=True)
    st.title("AccuLift Pro 2.0")
    st.markdown('<div class="sim-banner">SIMULATION ONLY — No real hardware is connected or controlled.</div>', unsafe_allow_html=True)

    unit_col, clock_col, stop_col, reset_col = st.columns([2.2, 2, 1.5, 1.5])
    unit = unit_col.selectbox("Display units", UNITS, key="units")
    clock_col.toggle("Run simulation clock", value=True, key="realtime")
    clock_col.caption(f"Simulation time · {lift.sim_time:.1f} s")
    stop_col.button("🛑 E-STOP", type="primary", key="emergency", width="stretch", on_click=perform, args=(lift.emergency_stop,))
    if lift.estop_pressed:
        reset_col.button("Release E-stop", width="stretch", on_click=perform, args=(lift.release_estop,))
    else:
        reset_col.button("Reset fault", width="stretch", on_click=perform, args=(lift.reset,))

    if lift.mode == "ESTOP":
        st.error("E-STOP LATCHED · Release, reset, then home. All simulated outputs are off.")
    elif lift.fault:
        st.error(f"FAULT · {lift.fault}. Clear the cause, reset, then home.")
    elif not lift.homed:
        st.warning("Not homed · Home the lift before positioning or starting the simulated router.")
    notice = st.session_state.get("notice", "")
    if notice:
        (st.error if st.session_state.get("notice_error") else st.caption)(notice)

    a, b, c, d = st.columns(4)
    a.metric("Work height", format_height(lift.relative_mm, unit))
    b.metric("Machine height", format_height(lift.height_mm, unit))
    c.metric("Controller", lift.mode)
    d.metric("Motor difference", f"{lift.skew_mm:.3f} mm")

    control, presets, calibration, settings, status = st.tabs(
        ["Lift control", "Presets", "Homing & probe", "Settings", "Status & faults"])
    blocked = lift.moving or lift.router_on or bool(lift.fault) or lift.mode == "ESTOP"
    with control:
        left, right = st.columns([1.1, 1])
        with left:
            st.markdown(lift_diagram(lift), unsafe_allow_html=True)
            st.caption(f"Motor A: {format_height(lift.motor_a_mm, unit)} · Motor B: {format_height(lift.motor_b_mm, unit)}")
            st.progress(min(1.0, max(0.0, lift.height_mm / lift.settings.travel_mm)), text="Machine travel")
        with right:
            st.subheader("Position the lift")
            st.caption("Work height is measured from your zero. Positive movement raises the bit.")
            symbol = "mm" if unit == UNITS[0] else "in"
            increment = st.selectbox("Jog increment", ["0.01", "0.1", "0.5", "1", "5"] if unit == UNITS[0]
                                     else ["1/64", "1/32", "1/16", "1/8", "1/4"], key=f"increment_{symbol}")
            inc = parse_height(increment, unit)
            up, down = st.columns(2)
            up.button(f"↑ Raise {increment} {symbol}", width="stretch", disabled=blocked or not lift.homed,
                      on_click=perform, args=(lift.jog, inc))
            down.button(f"↓ Lower {increment} {symbol}", width="stretch", disabled=blocked or not lift.homed,
                        on_click=perform, args=(lift.jog, -inc))
            speed = st.number_input("Movement speed (mm/s)", min_value=0.1,
                                    max_value=float(lift.settings.max_speed_mm_s),
                                    value=min(float(lift.speed_mm_s), float(lift.settings.max_speed_mm_s)),
                                    step=0.1, key=f"speed_{lift.settings.max_speed_mm_s}", disabled=lift.moving)
            lift.speed_mm_s = speed
            target = st.text_input(f"Target work height ({symbol})", "10" if symbol == "mm" else "1/4", key=f"target_{symbol}")
            st.button("Move to target", width="stretch", disabled=blocked or not lift.homed,
                      on_click=perform, args=(move_text, target, unit))
            z, gz, stop = st.columns(3)
            z.button("Set zero", disabled=blocked or not lift.homed, on_click=perform, args=(lift.set_zero,))
            gz.button("Go to zero", disabled=blocked or not lift.homed, on_click=perform, args=(lift.move_to, 0.0))
            stop.button("Stop motion", disabled=not lift.moving, on_click=perform, args=(lift.stop,))
            st.caption(f"Target: {format_height(lift.target_mm - lift.zero_mm, unit) if lift.target_mm is not None else '—'} · Zero at machine {lift.zero_mm:.3f} mm")

        st.subheader("Router & dust collection")
        r1, r2, r3, r4 = st.columns(4)
        r1.button("Start router", disabled=blocked or not lift.homed, width="stretch",
                  on_click=perform, args=(lift.set_router, True))
        r2.button("Stop router", disabled=not lift.router_on, width="stretch",
                  on_click=perform, args=(lift.set_router, False))
        r3.button("Release dust hold" if lift.dust_manual else "Hold dust on", width="stretch",
                  disabled=lift.mode in {"ESTOP", "FAULT"}, on_click=perform,
                  args=(lift.set_dust_manual, not lift.dust_manual))
        r4.metric("Dust collection", "ON" if lift.dust_on else "OFF")
        st.caption(f"Router: {'ON' if lift.router_on else 'OFF'} · Dust purge: {lift.dust_remaining:.1f} / 20.0 s remaining · Manual hold: {'ON' if lift.dust_manual else 'OFF'}")
        st.caption("Router start automatically starts dust. Router stop keeps dust on for 20 simulated seconds. E-stop turns both off immediately.")

    with presets:
        st.subheader("Saved work heights")
        st.caption("Presets follow your current work zero and keep their exact millimetre values when units change.")
        names = list(lift.presets)
        selected = st.selectbox("Preset", names, key="preset_selected") if names else None
        if selected:
            st.write(f"**{selected}** · {format_height(lift.presets[selected], unit)}")
            p1, p2 = st.columns(2)
            p1.button("Recall preset", disabled=blocked or not lift.homed, on_click=perform,
                      args=(lift.move_to, lift.presets[selected]))
            if p2.button("Delete preset"):
                del lift.presets[selected]
                lift.log(f"Preset deleted: {selected}")
                st.rerun(scope="fragment")
        with st.form("save_preset"):
            name = st.text_input("Preset name", value=selected or "My preset")
            default = from_mm(lift.presets.get(selected, lift.relative_mm), unit)
            value = st.text_input("Preset height (current units)", value=f"{default:.6f}")
            st.caption("Use an existing name to edit its height. A new name creates a preset.")
            if st.form_submit_button("Save preset"):
                perform(save_preset, name, value, unit)
                st.rerun(scope="fragment")
        st.button("Save current height as preset", on_click=perform,
                  args=(lift.save_preset, "Captured height", lift.relative_mm))

    with calibration:
        h, p = st.columns(2)
        with h:
            st.subheader("Machine homing")
            st.write("Moves both motors down to the lower switch. Establishes machine 0 mm and retains your work zero.")
            st.button("Home lift", disabled=blocked, width="stretch", on_click=perform, args=(lift.home,))
            st.write(f"Lower switch: **{'ACTIVE' if lift.limit_active('lower') else 'clear'}**")
            st.write(f"Upper switch: **{'ACTIVE' if lift.limit_active('upper') else 'clear'}**")
        with p:
            st.subheader("Touch probe calibration")
            st.write(f"Raises the bit at {lift.settings.probe_speed_mm_s:g} mm/s to a virtual plate at machine {lift.settings.probe_contact_mm:g} mm.")
            st.write(f"On contact: work zero = contact − {lift.settings.plate_thickness_mm:g} mm plate thickness. Lift stops at contact; there is no automatic retract.")
            st.button("Start touch probe", disabled=blocked or not lift.homed, width="stretch",
                      on_click=perform, args=(lift.probe,))
            st.caption("Lower the bit below the contact height first. Probe never runs with the router on.")
        st.button("Abort calibration", disabled=not lift.moving, on_click=perform, args=(lift.stop,))

    with settings:
        st.subheader("Virtual machine settings")
        st.caption("These are simulation assumptions, not recovered hardware specifications. Applying settings requires rehoming.")
        with st.form("machine_settings"):
            values = {}
            labels = {"travel_mm": "Travel (mm)", "max_speed_mm_s": "Maximum speed (mm/s)",
                      "home_speed_mm_s": "Homing speed (mm/s)", "probe_speed_mm_s": "Probe speed (mm/s)",
                      "skew_tolerance_mm": "Motor skew tolerance (mm)", "probe_contact_mm": "Probe contact machine height (mm)",
                      "plate_thickness_mm": "Probe plate thickness (mm)"}
            cols = st.columns(2)
            for i, (key, value) in enumerate(asdict(lift.settings).items()):
                values[key] = cols[i % 2].number_input(labels[key], value=float(value), step=0.1,
                                                     key=f"setting_{key}")
            if st.form_submit_button("Apply settings", disabled=blocked):
                perform(configure, values)
                st.rerun(scope="fragment")
        st.download_button("Export settings & presets", lift.export_config(), file_name="acculift-config.json",
                           mime="application/json")
        upload = st.file_uploader("Import settings & presets", type="json")
        st.button("Apply imported configuration", disabled=blocked, on_click=perform, args=(import_file, upload))
        st.caption("Each browser session has its own machine. Export to keep your presets and settings; a new session starts fresh.")

    with status:
        st.subheader("Status & diagnostics")
        s1, s2, s3, s4 = st.columns(4)
        s1.metric("Homed", "YES" if lift.homed else "NO")
        s2.metric("Virtual temperature", f"{lift.temperature_c:.1f} °C")
        s3.metric("Virtual humidity", f"{lift.humidity_pct:.1f}% RH")
        s4.metric("Probe input", lift.probe_sensor)
        st.write(f"Lower sensor: **{lift.lower_sensor}** · Upper sensor: **{lift.upper_sensor}** · Motor B stall: **{lift.stall_motor_b}**")
        st.caption("Sensor states and motor positions are simulated ground truth. Real open-loop steppers do not independently measure this position.")
        failure = st.selectbox("Inject a virtual failure", ["Motor B stall", "Motor B offset", "Lower stuck open",
            "Lower stuck closed", "Upper stuck open", "Upper stuck closed", "Probe stuck open", "Probe stuck closed"])
        f1, f2 = st.columns(2)
        f1.button("Inject failure", on_click=perform, args=(lift.inject, failure))
        f2.button("Repair simulated sensors & motors", disabled=lift.moving or lift.router_on,
                  on_click=perform, args=(lift.repair,))
        st.caption("Stalls fault once motor skew exceeds tolerance. Missing limit/probe signals fault at a virtual hard boundary. Repair clears injected causes; reset and home restore operation.")
        st.subheader("Simulation clock")
        st.caption("Live updates advance at up to 0.5 s per refresh. Hidden or disconnected tabs can slow or pause time. Manual advance works with the live clock paused.")
        t1, t2 = st.columns(2)
        t1.button("Advance 1 s", on_click=perform, args=(lift.tick, 1.0))
        t2.button("Advance 20 s", on_click=perform, args=(lift.tick, 20.0))
        st.subheader("Event log")
        st.dataframe(list(reversed(lift.events)), hide_index=True, width="stretch")
        st.download_button("Download event log", json.dumps(lift.events, indent=2),
                           file_name="acculift-events.json", mime="application/json")


dashboard()
