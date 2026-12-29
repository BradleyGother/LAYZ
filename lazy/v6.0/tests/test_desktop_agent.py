import pytest
import desktop_agent

def test_launch_accepts_any_installed_app_name_via_start_search(monkeypatch):
    calls=[]
    monkeypatch.setattr(desktop_agent.pyautogui,"press",lambda key:calls.append(("press",key)))
    monkeypatch.setattr(desktop_agent.pyautogui,"write",lambda text,interval:calls.append(("write",text)))
    monkeypatch.setattr(desktop_agent.time,"sleep",lambda seconds:None)
    result=desktop_agent.execute_action({"type":"launch","application":"Command Prompt"})
    assert result=={"status":"search_launched","application":"Command Prompt"}
    assert ("write","Command Prompt") in calls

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

def test_hotkey_allows_browser_address_bar_shortcut(monkeypatch):
    calls=[]
    monkeypatch.setattr(desktop_agent.pyautogui,"hotkey",lambda *keys:calls.append(keys))
    result=desktop_agent.execute_action({"type":"hotkey","text":"ctrl+l"})
    assert result=={"status":"shortcut_pressed","shortcut":"ctrl+l"}
    assert calls==[("ctrl","l")]

def test_scroll_rejects_out_of_bounds():
    with pytest.raises(ValueError): desktop_agent.execute_action({"type":"scroll","amount":99})

def test_finish_is_safe():
    assert desktop_agent.execute_action({"type":"finish"})=={"status":"finished"}

def test_press_rejects_delete_key():
    with pytest.raises(ValueError):
        desktop_agent.execute_action({"type":"press","key":"delete"})

def test_hotkey_allows_explicit_paste_shortcut(monkeypatch):
    calls=[]
    monkeypatch.setattr(desktop_agent.pyautogui,"hotkey",lambda *keys:calls.append(keys))
    result=desktop_agent.execute_action({"type":"hotkey","text":"ctrl+v"})
    assert result=={"status":"shortcut_pressed","shortcut":"ctrl+v"}
    assert calls==[("ctrl","v")]

def test_direct_chrome_launch_uses_approved_start_menu_route(monkeypatch):
    calls=[]
    monkeypatch.setattr(desktop_agent.pyautogui,"press",lambda key:calls.append(("press",key)))
    monkeypatch.setattr(desktop_agent.pyautogui,"write",lambda text,interval:calls.append(("write",text)))
    monkeypatch.setattr(desktop_agent.time,"sleep",lambda seconds:None)
    result=desktop_agent.execute_action({"type":"launch","application":"Google Chrome"})
    assert result=={"status":"search_launched","application":"Google Chrome"}
    assert calls[0]==("press","win")
    assert ("write","Google Chrome") in calls

def test_launch_search_uses_start_menu_without_shell(monkeypatch):
    calls=[]
    monkeypatch.setattr(desktop_agent.pyautogui,"press",lambda key:calls.append(("press",key)))
    monkeypatch.setattr(desktop_agent.pyautogui,"write",lambda text,interval:calls.append(("write",text)))
    monkeypatch.setattr(desktop_agent.time,"sleep",lambda seconds:None)
    result=desktop_agent.execute_action({"type":"launch_search","application":"Google Chrome"})
    assert result["status"]=="search_launched"
    assert ("write","Google Chrome") in calls
    assert calls[0]==("press","win")

@pytest.mark.parametrize("name",["cmd","PowerShell","Windows Terminal","Registry Editor","Task Manager","Settings"])
def test_launch_search_accepts_other_installed_windows_applications(name,monkeypatch):
    calls=[]
    monkeypatch.setattr(desktop_agent.pyautogui,"press",lambda key:calls.append(("press",key)))
    monkeypatch.setattr(desktop_agent.pyautogui,"write",lambda text,interval:calls.append(("write",text)))
    monkeypatch.setattr(desktop_agent.time,"sleep",lambda seconds:None)
    result=desktop_agent.execute_action({"type":"launch_search","application":name})
    assert result=={"status":"search_launched","application":name}
    assert ("write",name) in calls

@pytest.mark.parametrize("name",["terminal","windows terminal","cmd.exe","command","administrator","device manager","event viewer","control panel","services.msc","taskmgr","regedit.exe","Windows Tools","some random application"])
def test_launch_search_accepts_unlisted_names_without_shell_execution(name,monkeypatch):
    calls=[]
    monkeypatch.setattr(desktop_agent.pyautogui,"press",lambda key:calls.append(("press",key)))
    monkeypatch.setattr(desktop_agent.pyautogui,"write",lambda text,interval:calls.append(("write",text)))
    monkeypatch.setattr(desktop_agent.time,"sleep",lambda seconds:None)
    result=desktop_agent.execute_action({"type":"launch_search","application":name})
    assert result["status"]=="search_launched"
    assert ("write",name) in calls

def test_launch_search_normalizes_spacing_for_approved_name(monkeypatch):
    calls=[]
    monkeypatch.setattr(desktop_agent.pyautogui,"press",lambda key:calls.append(("press",key)))
    monkeypatch.setattr(desktop_agent.pyautogui,"write",lambda text,interval:calls.append(("write",text)))
    monkeypatch.setattr(desktop_agent.time,"sleep",lambda seconds:None)
    result=desktop_agent.execute_action({"type":"launch_search","application":"  GOOGLE   CHROME "})
    assert result=={"status":"search_launched","application":"GOOGLE CHROME"}
    assert ("write","GOOGLE CHROME") in calls

def test_hotkey_rejects_save_shortcut_pending_confirmation_flow():
    with pytest.raises(ValueError):
        desktop_agent.execute_action({"type":"hotkey","text":"ctrl+s"})

def test_action_rejects_fields_not_valid_for_its_action_type():
    with pytest.raises(ValueError):
        desktop_agent.execute_action({"type":"type","text":"hello","x":100,"y":100})


def test_type_uses_reliable_key_interval(monkeypatch):
    calls=[]
    monkeypatch.setattr(desktop_agent.pyautogui,"write",lambda text,interval:calls.append((text,interval)))
    result=desktop_agent.execute_action({"type":"type","text":"i love myself"})
    assert result=={"status":"typed","characters":13}
    assert calls==[("i love myself",0.04)]


def test_direct_steam_launch_uses_approved_start_menu_route(monkeypatch):
    calls=[]
    monkeypatch.setattr(desktop_agent.pyautogui,"press",lambda key:calls.append(("press",key)))
    monkeypatch.setattr(desktop_agent.pyautogui,"write",lambda text,interval:calls.append(("write",text)))
    monkeypatch.setattr(desktop_agent.time,"sleep",lambda seconds:None)
    result=desktop_agent.execute_action({"type":"launch","application":"steam"})
    assert result=={"status":"search_launched","application":"Steam"}
    assert calls[0]==("press","win")
    assert ("write","Steam") in calls


def test_launch_search_allows_steam(monkeypatch):
    calls=[]
    monkeypatch.setattr(desktop_agent.pyautogui,"press",lambda key:calls.append(("press",key)))
    monkeypatch.setattr(desktop_agent.pyautogui,"write",lambda text,interval:calls.append(("write",text)))
    monkeypatch.setattr(desktop_agent.time,"sleep",lambda seconds:None)
    result=desktop_agent.execute_action({"type":"launch_search","application":"Steam"})
    assert result=={"status":"search_launched","application":"Steam"}
    assert ("write","Steam") in calls

def test_launch_accepts_any_application_name_via_start_search(monkeypatch):
    calls=[]
    monkeypatch.setattr(desktop_agent.pyautogui,"press",lambda key:calls.append(("press",key)))
    monkeypatch.setattr(desktop_agent.pyautogui,"write",lambda text,interval:calls.append(("write",text)))
    monkeypatch.setattr(desktop_agent.time,"sleep",lambda seconds:None)
    result=desktop_agent.execute_action({"type":"launch","application":"My Custom App"})
    assert result=={"status":"search_launched","application":"My Custom App"}
    assert ("write","My Custom App") in calls


def test_launch_executes_existing_exe_path_without_shell(monkeypatch, tmp_path):
    executable=tmp_path/"Custom App.exe"
    executable.write_bytes(b"test")
    calls=[]
    monkeypatch.setattr(desktop_agent.subprocess,"Popen",lambda command,**kwargs:calls.append((command,kwargs)))
    result=desktop_agent.execute_action({"type":"launch","application":str(executable)})
    assert result["status"]=="launched"
    assert calls[0][0]==[str(executable.resolve())]
    assert calls[0][1]["shell"] is False
    assert calls[0][1]["cwd"]==str(tmp_path.resolve())


def test_launch_rejects_missing_or_non_exe_paths(tmp_path):
    missing=tmp_path/"missing.exe"
    with pytest.raises(FileNotFoundError):
        desktop_agent.execute_action({"type":"launch","application":str(missing)})
    not_exe=tmp_path/"script.bat"
    not_exe.write_text("echo unsafe")
    with pytest.raises(FileNotFoundError):
        desktop_agent.execute_action({"type":"launch","application":str(not_exe)})


def test_launch_bare_exe_resolves_through_path_without_shell(monkeypatch, tmp_path):
    executable=tmp_path/"notepad.exe"
    executable.write_bytes(b"test")
    calls=[]
    monkeypatch.setattr(desktop_agent.shutil,"which",lambda name:str(executable) if name=="notepad.exe" else None)
    monkeypatch.setattr(desktop_agent.subprocess,"Popen",lambda command,**kwargs:calls.append((command,kwargs)))
    result=desktop_agent.execute_action({"type":"launch","application":"notepad.exe"})
    assert result["status"]=="launched"
    assert calls[0][0]==[str(executable.resolve())]
    assert calls[0][1]["shell"] is False


def test_launch_bare_exe_falls_back_to_start_menu_search(monkeypatch):
    calls=[]
    monkeypatch.setattr(desktop_agent.shutil,"which",lambda name:None)
    monkeypatch.setattr(desktop_agent.pyautogui,"press",lambda key:calls.append(("press",key)))
    monkeypatch.setattr(desktop_agent.pyautogui,"write",lambda text,interval:calls.append(("write",text)))
    monkeypatch.setattr(desktop_agent.time,"sleep",lambda seconds:None)
    result=desktop_agent.execute_action({"type":"launch","application":"SomeInstalledApp.exe"})
    assert result=={"status":"search_launched","application":"SomeInstalledApp"}
    assert ("write","SomeInstalledApp") in calls


def test_notepad_launches_directly_from_windows_system_directory(monkeypatch, tmp_path):
    system_root = tmp_path / "Windows"
    system32 = system_root / "System32"
    system32.mkdir(parents=True)
    notepad = system32 / "notepad.exe"
    notepad.write_bytes(b"test")
    calls = []
    monkeypatch.setenv("WINDIR", str(system_root))
    monkeypatch.setattr(desktop_agent.subprocess, "Popen",
                        lambda command, **kwargs: calls.append((command, kwargs)))
    result = desktop_agent.execute_action({"type": "launch", "application": "notepad"})
    assert result["status"] == "launched"
    assert calls[0][0] == [str(notepad.resolve())]
    assert calls[0][1]["shell"] is False
