import pytest
import desktop_agent

def test_launch_rejects_unapproved_app():
    with pytest.raises(ValueError): desktop_agent.execute_action({"type":"launch","application":"cmd"})

def test_action_rejects_unknown_fields():
    with pytest.raises(ValueError): desktop_agent.execute_action({"type":"type","text":"hello","command":"whoami"})

def test_type_rejects_non_ascii():
    with pytest.raises(ValueError): desktop_agent.execute_action({"type":"type","text":"password 🔑"})

def test_type_rejects_empty_text():
    with pytest.raises(ValueError): desktop_agent.execute_action({"type":"type","text":""})

def test_press_rejects_unapproved_key():
    with pytest.raises(ValueError): desktop_agent.execute_action({"type":"press","key":"f12"})

def test_hotkey_rejects_unapproved_shortcut():
    with pytest.raises(ValueError): desktop_agent.execute_action({"type":"hotkey","text":"win+r"})

def test_scroll_rejects_out_of_bounds():
    with pytest.raises(ValueError): desktop_agent.execute_action({"type":"scroll","amount":99})

def test_finish_is_safe():
    assert desktop_agent.execute_action({"type":"finish"})=={"status":"finished"}

def test_press_rejects_delete_key():
    with pytest.raises(ValueError):
        desktop_agent.execute_action({"type":"press","key":"delete"})

def test_hotkey_rejects_paste_shortcut():
    with pytest.raises(ValueError):
        desktop_agent.execute_action({"type":"hotkey","text":"ctrl+v"})
