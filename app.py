"""Touchscreen HMI with separate simulator tools; never controls hardware."""

from dataclasses import asdict
import json
import time

import streamlit as st

from acculift.hmi import dispatch, snapshot, touchscreen
from acculift.model import Lift
from acculift.units import UNITS

st.set_page_config(page_title="AccuLift Pro · Touchscreen simulator", page_icon="↕", layout="wide")
st.markdown("""<style>
 .block-container{padding:2.3rem 1.5rem 1rem; max-width:1510px}
 [data-testid="stHeader"]{background:transparent;height:2rem}
 [data-testid="stSidebar"]{min-width:245px;max-width:280px}
 [data-testid="stSidebar"] .block-container{padding-top:1rem}
 .sim-heading{font:600 12px sans-serif;letter-spacing:2px;color:#83a2b2;margin-bottom:10px}
 .sim-note{color:#8fa2ad;font:13px sans-serif;margin:12px 0}
 </style>""", unsafe_allow_html=True)

if "lift" not in st.session_state:
    st.session_state.lift = Lift()
    st.session_state.last_tick = time.monotonic()
    st.session_state.notice = "Home the lift to establish the machine reference."
    st.session_state.notice_error = False
    st.session_state.animation_epoch = 0


def advance_clock():
    now = time.monotonic()
    elapsed = min(max(0, now - st.session_state.last_tick), 0.5)
    st.session_state.last_tick = now
    if st.session_state.get("realtime", True):
        st.session_state.lift.tick(elapsed)


def command(payload):
    advance_clock()
    try:
        dispatch(st.session_state.lift, payload, st.session_state.get("units", UNITS[0]))
        st.session_state.notice = "Command accepted."
        st.session_state.notice_error = False
        if payload["action"] in {"estop", "reset", "repair", "advance", "settings", "import"}:
            st.session_state.animation_epoch += 1
    except (ValueError, TypeError, KeyError) as exc:
        st.session_state.notice = str(exc)
        st.session_state.notice_error = True


def on_screen_command():
    payload = st.session_state.get("touchscreen", {}).get("command")
    if payload:
        command(payload)
        st.session_state.refresh_controls = True


def on_clock_change():
    st.session_state.last_tick = time.monotonic()
    st.session_state.animation_epoch += 1


def apply_import(uploaded):
    if uploaded is None or uploaded.size > 50_000:
        st.session_state.notice = "Choose a configuration JSON file smaller than 50 KB."
        st.session_state.notice_error = True
        return
    try:
        text = uploaded.getvalue().decode("utf-8")
    except UnicodeDecodeError:
        st.session_state.notice = "Configuration must be UTF-8 JSON."
        st.session_state.notice_error = True
        return
    command({"action": "import", "value": text})


with st.sidebar:
    st.markdown("### Simulator settings")
    st.caption("Tools outside the Arduino display")
    st.selectbox("Display units", UNITS, key="units")
    st.toggle("Run simulation clock", value=True, key="realtime", on_change=on_clock_change)
    a, b = st.columns(2)
    a.button("Advance 1 s", on_click=command, args=({"action": "advance", "value": 1.0},), width="stretch")
    b.button("Advance 20 s", on_click=command, args=({"action": "advance", "value": 20.0},), width="stretch")
    st.caption("Pause the clock for repeatable demonstrations. Time can slow or pause in an inactive tab.")
    with st.expander("Fault simulation"):
        failure = st.selectbox("Inject a virtual failure", ["Motor B stall", "Motor B offset", "Lower stuck open",
            "Lower stuck closed", "Upper stuck open", "Upper stuck closed", "Probe stuck open", "Probe stuck closed"])
        st.button("Inject failure", on_click=command, args=({"action": "inject", "value": failure},), width="stretch")
        st.button("Repair sensors & motors", on_click=command, args=({"action": "repair"},), width="stretch")
        st.caption("Repair clears injected causes. Reset and home on the touchscreen to recover.")
    with st.expander("Configuration backup"):
        st.download_button("Export settings & presets", st.session_state.lift.export_config(),
                           file_name="acculift-config.json", mime="application/json", width="stretch")
        upload = st.file_uploader("Import configuration", type="json")
        st.button("Apply imported configuration", on_click=apply_import, args=(upload,), width="stretch")
    st.divider()
    st.caption("SIMULATION ONLY\n\nNo motors, router, relays or sensors are connected or controlled.")

st.markdown('<div class="sim-heading">ARDUINO DISPLAY PREVIEW · 800 × 480</div>', unsafe_allow_html=True)


@st.fragment(run_every=0.1)
def live_display():
    # Refresh backups and logs on commands, while periodic ticks update only the screen.
    if st.session_state.pop("refresh_controls", False):
        st.rerun()
    advance_clock()
    data = snapshot(st.session_state.lift, st.session_state.units,
                    live=st.session_state.realtime,
                    epoch=st.session_state.animation_epoch,
                    notice=st.session_state.notice,
                    error=st.session_state.notice_error)
    touchscreen(data=data, key="touchscreen", on_command_change=on_screen_command)


live_display()
st.markdown('<div class="sim-note">SIMULATION ONLY · The control panel keeps an 800 × 480 design grid and scales to your browser. '
            'The router view is a separate simulator aid. Final Arduino firmware is not implemented yet.</div>', unsafe_allow_html=True)
with st.expander("Event log & machine details"):
    st.json({"settings": asdict(st.session_state.lift.settings), "simulation_only": True})
    st.dataframe(list(reversed(st.session_state.lift.events)), hide_index=True, width="stretch")
    st.download_button("Download event log", json.dumps(st.session_state.lift.events, indent=2),
                       file_name="acculift-events.json", mime="application/json")
