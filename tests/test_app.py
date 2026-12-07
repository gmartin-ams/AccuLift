from pathlib import Path

from streamlit.testing.v1 import AppTest


def app():
    at = AppTest.from_file(Path(__file__).resolve().parents[1] / "app.py", default_timeout=15).run()
    at.toggle(key="realtime").set_value(False).run()
    assert not at.exception
    return at


def click(at, label):
    next(b for b in at.button if b.label == label).click().run()
    assert not at.exception


def test_full_operator_workflow():
    at = app()
    assert any("SIMULATION ONLY" in x.value for x in at.markdown)
    click(at, "Home lift")
    click(at, "Advance 20 s")
    assert at.session_state.lift.homed
    at.text_input(key="target_mm").set_value("12.7").run()
    click(at, "Move to target")
    click(at, "Advance 20 s")
    assert abs(at.session_state.lift.height_mm - 12.7) < 1e-6
    click(at, "Set zero")
    assert abs(at.session_state.lift.relative_mm) < 1e-6
    at.selectbox(key="units").select("Imperial (fractional)").run()
    assert not at.exception
    click(at, "Start router")
    assert at.session_state.lift.router_on and at.session_state.lift.dust_on
    click(at, "Stop router")
    assert at.session_state.lift.dust_on
    click(at, "Advance 20 s")
    assert not at.session_state.lift.dust_on
    click(at, "🛑 E-STOP")
    assert at.session_state.lift.mode == "ESTOP"
    click(at, "Release E-stop")
    click(at, "Reset fault")
    assert at.session_state.lift.mode == "IDLE"
    assert not at.session_state.lift.homed


def test_ui_reports_bad_target_and_fault_repair():
    at = app()
    click(at, "Home lift")
    click(at, "Advance 20 s")
    at.text_input(key="target_mm").set_value("nonsense").run()
    click(at, "Move to target")
    assert any("Enter a decimal" in e.value for e in at.error)
    next(s for s in at.selectbox if s.label == "Inject a virtual failure").select("Motor B offset").run()
    click(at, "Inject failure")
    assert at.session_state.lift.fault
    click(at, "Repair simulated sensors & motors")
    click(at, "Reset fault")
    assert not at.session_state.lift.fault


def test_preset_edit_delete_and_settings_apply():
    at = app()
    next(t for t in at.text_input if t.label == "Preset name").set_value("My cut")
    next(t for t in at.text_input if t.label == "Preset height (current units)").set_value("8.5")
    click(at, "Save preset")
    assert at.session_state.lift.presets["My cut"] == 8.5
    at.selectbox(key="preset_selected").select("My cut").run()
    next(t for t in at.text_input if t.label == "Preset height (current units)").set_value("9.5")
    click(at, "Save preset")
    assert at.session_state.lift.presets["My cut"] == 9.5
    click(at, "Delete preset")
    assert "My cut" not in at.session_state.lift.presets
    at.number_input(key="setting_travel_mm").set_value(120.0)
    click(at, "Apply settings")
    assert at.session_state.lift.settings.travel_mm == 120
    assert not at.session_state.lift.homed


def test_probe_through_controls():
    at = app()
    click(at, "Home lift")
    click(at, "Advance 20 s")
    click(at, "Start touch probe")
    click(at, "Advance 20 s")
    assert abs(at.session_state.lift.zero_mm - 28) < 1e-6
    assert not at.session_state.lift.moving
