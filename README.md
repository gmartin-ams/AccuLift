# AccuLift Pro 2.0 — Streamlit simulation

**SIMULATION ONLY. No real motors, router, relays, probe, sensors or dust collector are connected or controlled.**

A working digital prototype of a precision woodworking router lift. It models the recovered AccuLift requirements before choosing or purchasing hardware. Two simulated motors move together, and the control panel exposes motion, calibration, router/dust timing and fault recovery.

## Run locally

Use Python **3.13** (tested with 3.13.2).

```bash
git clone https://github.com/gmartin-ams/AccuLift.git
cd AccuLift
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m streamlit run app.py
```

On Windows, activate with `.venv\Scripts\activate` instead. Open the local address printed by Streamlit, normally `http://localhost:8501`.

## First demonstration

1. Open **Homing & probe** and click **Home lift**. Both virtual motors travel from 20 mm to the lower switch at machine 0 mm.
2. In **Lift control**, enter a target such as `12.7` mm and select **Move to target**. Watch the positions change progressively.
3. Select **Set zero**, jog upward, then **Go to zero**. Machine position and work height remain distinct.
4. Switch to decimal or fractional inches. Fractional input accepts `1/4`, `1 1/2`, and `-1 1/4`; the readout rounds to the nearest 1/64 inch without changing stored coordinates.
5. Open **Presets** to recall a height, save a new one, edit an existing name or delete it.
6. Try **Start touch probe** from below the configured contact height. With the defaults, contact occurs at machine 30 mm. A 2 mm plate sets work zero to machine 28 mm; work height at contact is therefore 2 mm. The lift stops at contact with no automatic retract.
7. Start the simulated router. Dust starts automatically. Stop the router and watch the **20-second** purge count down.
8. Press **E-STOP** during motion. Release it, reset, then home; interrupted commands never resume automatically.
9. In **Status & faults**, inject **Motor B stall**, command a move and observe the motor difference fault. Stop/repair, reset and home to recover.

For repeatable demonstrations, turn off **Run simulation clock** and use **Advance 1 s** or **Advance 20 s** in Status & faults. These buttons advance the whole machine, including active motion and dust timing.

## Implemented behavior

| Recovered requirement | Simulation behavior |
| --- | --- |
| Two synchronized NEMA 17 motors / TB6600 drivers | Separate virtual motor positions, simultaneous motion, stall/offset injection and skew fault; no driver communication |
| Raise/lower, adjustable increments and speed | Progressive constant-speed motion, selectable jog increments and speed in mm/s |
| Positioning and reference | Absolute machine bounds; target work height; set zero and go to zero |
| Metric / imperial | Millimetres, decimal inches and fractional inches; exact internal millimetre storage |
| Predefined and user presets | Save, update, delete and recall heights relative to current work zero |
| Homing and travel limits | Lower-switch homing; upper/lower limit indicators; stuck open/closed injection; virtual hard boundaries |
| Touch probe | Upward search, plate offset calibration, absent/pretriggered probe faults |
| Dual motor status | Individual positions, difference threshold, latched synchronization faults |
| Router and dust control | Router state, automatic dust start, 20-second off delay, optional manual dust hold |
| E-stop and fault reset | Immediate simulated output shutdown, release/reset sequence, rehoming after faults |
| Environmental readings | Clearly virtual temperature and humidity; no BME280 connection |
| Settings and status | Validated machine settings, configuration JSON import/export and downloadable event log |

The source conversation also mentioned a calculator, screen sleep, a startup animation, swipe navigation, physical buttons/encoder, MCP23017 and branding assets. Those are future interface/hardware work, outside this simulation's requested scope.

## Coordinates, interlocks and assumptions

The recovered conversation supplies functional requirements but **does not establish actual travel, speed, accuracy, screw pitch, probe geometry or motor sizing**. All numerical defaults below are editable simulation assumptions:

| Parameter | Default |
| --- | --- |
| Machine travel | 0–100 mm; positive is upward |
| Startup position | 20 mm, unhomed |
| Movement / maximum speed | 5 / 20 mm/s |
| Homing / probe speed | 10 / 2 mm/s |
| Motor difference tolerance | 0.5 mm |
| Probe contact / plate thickness | Machine 30 mm / 2 mm |
| Dust off delay | Fixed 20 simulated seconds |

Work height = mean motor position − work zero. Homing establishes machine 0 and **retains work zero**. Set Zero changes only work zero. Presets store work heights; changing work zero changes their machine destinations. Every destination is checked against machine travel after applying the offset.

Motion and router startup require homing. The router must be off before movement or calibration. Settings can only change while stopped and require rehoming. Normal limits permit movement away from the boundary. An unexpected active switch faults movement in that direction. A missing boundary switch faults at the virtual hard stop. The model never moves beyond configured travel, even if sensors fail.

Ordinary faults stop motion/router and allow a running dust purge to finish. **E-stop overrides the purge and manual dust hold, immediately turning all simulated outputs off.** It invalidates homing. Release does not reset the latch. Reset never restarts motion or the router. Clear injected failures and use virtual repair to align the motors before resetting a motor fault.

This is a functional model, not a physics or safety validation. It omits acceleration, backlash, load, step pulses, real contact debounce, independent per-motor home switches, encoder feedback and mains switching. The displayed motor positions are simulated ground truth; real open-loop step counts are not measured physical positions. Do not adapt this app to drive workshop equipment.

## Sessions and clock

Each browser session has an isolated in-memory machine. Presets/settings survive normal reruns in that session. They do not persist across a new session or server restart; use **Export settings & presets** and import the JSON later. Import validates the complete file before applying it and never imports motor positions, router state or running commands. No database, credentials or cloud secrets are needed.

The dashboard refreshes every 0.2 seconds while active. Each refresh advances at most 0.5 seconds to avoid large jumps after inactivity. Hidden/disconnected tabs can slow or pause simulation time, so the 20-second purge is measured in **simulation time**, not guaranteed wall-clock time. Manual time advances remain available when the live clock is paused. Logs retain the latest 200 events.

## Tests

```bash
python -m pip install -r requirements-dev.txt
python -m pytest -q
```

The suite checks progressive/synchronized motion, coordinate limits, homing, probe offsets/failures, motor faults, e-stop/recovery, exact dust-delay boundaries, unit conversion, configuration validation and session isolation. Streamlit AppTest exercises the operator controls through homing, positioning, units, router/dust timing, bad input and fault recovery. GitHub Actions runs the suite on pushes and pull requests with Python 3.13.

## Deploy on Streamlit Community Cloud

1. Sign in at [Streamlit Community Cloud](https://share.streamlit.io/) with your GitHub account.
2. Select **Create app**, then choose the existing GitHub app/repository option if prompted.
3. Set repository to **gmartin-ams/AccuLift**, branch to **main**, and main file path to **app.py**.
4. In **Advanced settings**, select Python **3.13**. No secrets are required.
5. Choose an available app URL and deploy. Community Cloud reads the root `requirements.txt`.
6. Once the app opens, confirm the simulation banner is visible and perform the first demonstration above.

If installation fails, check that the deployment uses Python 3.13 and the committed dependency versions. For a missing module, inspect the deployment logs and confirm `requirements.txt` is at the repository root. If an update is not visible, verify the deployed branch and reboot the app from its management menu.

Official documentation: [deployment](https://docs.streamlit.io/deploy/streamlit-community-cloud/deploy-your-app/deploy), [dependencies](https://docs.streamlit.io/deploy/streamlit-community-cloud/deploy-your-app/app-dependencies), [timed fragments](https://docs.streamlit.io/develop/api-reference/execution-flow/st.fragment), [AppTest](https://docs.streamlit.io/develop/api-reference/app-testing/st.testing.v1.apptest).

## Project layout

```text
app.py                     Streamlit control panel and virtual lift drawing
acculift/model.py          Pure-Python deterministic machine and fault model
acculift/units.py          Unit conversion, fractional parsing and formatting
tests/                    Model and Streamlit operator workflow tests
.streamlit/config.toml    Theme and telemetry setting
.github/workflows/tests.yml
requirements.txt          Runtime dependency
requirements-dev.txt      Runtime plus test dependency
```

Functional scope was recovered from the supplied **Restart AccuLift Project** conversation. Hardware names describe the original concept, not devices supported by this repository.
