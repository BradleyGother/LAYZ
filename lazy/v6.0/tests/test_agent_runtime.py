import json
import pytest
import agent_runtime

class FakeResponse:
    def raise_for_status(self): pass
    def json(self):
        return {"message":{"content":json.dumps({"action":{"type":"finish"},"reason":"Task completed."})}}

class FakeClient:
    def __init__(self,*a,**k): pass
    def __enter__(self): return self
    def __exit__(self,*a): pass
    def post(self,*a,**k): return FakeResponse()

def test_planner_accepts_strict_finish_envelope(monkeypatch):
    monkeypatch.setattr(agent_runtime.httpx,"Client",FakeClient)
    controller=agent_runtime.AgentController("http://127.0.0.1:11434","qwen2.5vl:3b")
    result=controller._plan("image")
    assert result["action"]=={"type":"finish"}

def test_planner_rejects_invalid_envelope(monkeypatch):
    class BadResponse(FakeResponse):
        def json(self): return {"message":{"content":'{"action":"shell","reason":"bad","extra":1}'}}
    class BadClient(FakeClient):
        def post(self,*a,**k): return BadResponse()
    monkeypatch.setattr(agent_runtime.httpx,"Client",BadClient)
    controller=agent_runtime.AgentController("http://127.0.0.1:11434","qwen2.5vl:3b")
    with pytest.raises(ValueError): controller._plan("image")

def test_start_rejects_empty_task():
    controller=agent_runtime.AgentController("http://127.0.0.1:11434","qwen2.5vl:3b")
    with pytest.raises(ValueError): controller.start(" ")

def test_start_prevents_concurrent_tasks(monkeypatch):
    controller=agent_runtime.AgentController("http://127.0.0.1:11434","qwen2.5vl:3b")
    class RunningThread:
        def is_alive(self): return True
    controller._thread=RunningThread()
    with pytest.raises(RuntimeError): controller.start("Open Notepad")

@pytest.mark.parametrize("kind,coordinates,expected", [
    ("click", {"x": 500, "y": 300}, {"x": 1000, "y": 600}),
    ("move", {"x": 500, "y": 300}, {"x": 1000, "y": 600}),
    ("drag", {"x1": 100, "y1": 200, "x2": 500, "y2": 600},
     {"x1": 200, "y1": 400, "x2": 1000, "y2": 1200}),
])
def test_pointer_coordinates_scale_to_native_display(kind, coordinates, expected):
    action = agent_runtime.scale_action({"type": kind, **coordinates},
                                        {"width": 2880, "height": 1800})
    assert {key: action[key] for key in expected} == expected

def test_pointer_coordinates_keep_native_scale_on_standard_display():
    action = agent_runtime.scale_action(
        {"type": "move", "x": 500, "y": 300},
        {"width": 1280, "height": 720},
    )
    assert (action["x"], action["y"]) == (500, 300)

def test_non_pointer_action_is_not_scaled():
    action = {"type": "type", "text": "hello"}
    assert agent_runtime.scale_action(action, {"width": 2880, "height": 1800}) is action

def test_agent_run_executes_validated_action_then_finishes(monkeypatch):
    monkeypatch.setattr(agent_runtime, "capture_screen", lambda: "fake-image")
    executed=[]
    monkeypatch.setattr(agent_runtime, "execute_action", lambda action: executed.append(action) or {"status":"typed","characters":2})
    controller=agent_runtime.AgentController("http://127.0.0.1:11434","qwen2.5vl:3b")
    plans=iter([
        {"action":{"type":"type","text":"hi"},"reason":"Enter a short test string."},
        {"action":{"type":"finish"},"reason":"The task is complete."},
    ])
    monkeypatch.setattr(controller,"_plan",lambda screenshot: next(plans))
    controller._run()
    assert executed==[{"type":"type","text":"hi"}]
    assert controller.status()["state"]=="completed"
    assert controller.status()["steps"]==1

def test_agent_run_does_not_act_after_stop_during_planning(monkeypatch):
    monkeypatch.setattr(agent_runtime, "capture_screen", lambda: "fake-image")
    executed=[]
    monkeypatch.setattr(agent_runtime, "execute_action", lambda action: executed.append(action))
    controller=agent_runtime.AgentController("http://127.0.0.1:11434","qwen2.5vl:3b")
    def stop_during_plan(screenshot):
        controller._stop.set()
        return {"action":{"type":"type","text":"should not type"},"reason":"Test stop."}
    monkeypatch.setattr(controller,"_plan",stop_during_plan)
    controller._run()
    assert executed==[]
    assert controller.status()["state"]=="stopped"

@pytest.mark.parametrize("planned,expected", [
    ({"type":"click","x":400,"y":250},{"type":"click","x":800,"y":500}),
    ({"type":"move","x":400,"y":250},{"type":"move","x":800,"y":500}),
    ({"type":"drag","x1":100,"y1":100,"x2":400,"y2":250},
     {"type":"drag","x1":200,"y1":200,"x2":800,"y2":500}),
])
def test_agent_scales_every_pointer_action_before_execution(monkeypatch, planned, expected):
    monkeypatch.setattr(agent_runtime, "capture_screen", lambda: "fake-image")
    monkeypatch.setattr(agent_runtime, "screen_size", lambda: {"width":2880,"height":1800})
    executed=[]
    monkeypatch.setattr(agent_runtime, "execute_action",
                        lambda action: executed.append(action) or {"status":"ok"})
    controller=agent_runtime.AgentController("http://127.0.0.1:11434","qwen2.5vl:3b")
    plans=iter([
        {"action":planned,"reason":"Perform the pointer operation."},
        {"action":{"type":"finish"},"reason":"Done."},
    ])
    monkeypatch.setattr(controller,"_plan",lambda screenshot: next(plans))
    controller._run()
    assert executed == [expected]

def test_planner_accepts_direct_action_object(monkeypatch):
    class DirectResponse(FakeResponse):
        def json(self):
            return {"message":{"content":json.dumps({"type":"launch","application":"notepad"})}}
    class DirectClient(FakeClient):
        def post(self,*a,**k): return DirectResponse()
    monkeypatch.setattr(agent_runtime.httpx,"Client",DirectClient)
    controller=agent_runtime.AgentController("http://127.0.0.1:11434","qwen2.5vl:3b")
    result=controller._plan("image")
    assert result["action"]=={"type":"launch","application":"notepad"}
    assert isinstance(result["reason"],str)

def test_planner_keeps_nested_action_envelope(monkeypatch):
    class ExtraResponse(FakeResponse):
        def json(self):
            return {"message":{"content":json.dumps({
                "action":{"type":"finish"},"reason":"Done.","confidence":0.9
            })}}
    class ExtraClient(FakeClient):
        def post(self,*a,**k): return ExtraResponse()
    monkeypatch.setattr(agent_runtime.httpx,"Client",ExtraClient)
    controller=agent_runtime.AgentController("http://127.0.0.1:11434","qwen2.5vl:3b")
    result=controller._plan("image")
    assert result["action"]=={"type":"finish"}
    assert result["reason"]=="Done."

def test_planner_rejects_response_without_action(monkeypatch):
    class MissingResponse(FakeResponse):
        def json(self):
            return {"message":{"content":json.dumps({"reason":"No action"})}}
    class MissingClient(FakeClient):
        def post(self,*a,**k): return MissingResponse()
    monkeypatch.setattr(agent_runtime.httpx,"Client",MissingClient)
    controller=agent_runtime.AgentController("http://127.0.0.1:11434","qwen2.5vl:3b")
    with pytest.raises(ValueError, match="no action object or action type"):
        controller._plan("image")

def test_agent_suppresses_repeated_launch_of_same_application(monkeypatch):
    monkeypatch.setattr(agent_runtime, "capture_screen", lambda: "fake-image")
    executed = []
    monkeypatch.setattr(agent_runtime, "execute_action",
                        lambda action: executed.append(action) or {"status": "launched" if action["type"] == "launch" else "typed"})
    controller = agent_runtime.AgentController("http://127.0.0.1:11434", "qwen2.5vl:3b")
    plans = iter([
        {"action": {"type": "launch", "application": "notepad"}, "reason": "Open Notepad."},
        {"action": {"type": "launch", "application": "notepad"}, "reason": "Try opening Notepad again."},
        {"action": {"type": "type", "text": "Hello from LAZY."}, "reason": "Enter the requested text."},
        {"action": {"type": "finish"}, "reason": "Text entered."},
    ])
    monkeypatch.setattr(controller, "_plan", lambda screenshot: next(plans))
    monkeypatch.setattr(controller._stop, "wait", lambda timeout: False)
    controller._run()
    assert executed == [
        {"type": "launch", "application": "notepad"},
        {"type": "type", "text": "Hello from LAZY."},
    ]
    assert controller.status()["state"] == "completed"
    assert controller.status()["steps"] == 3

def test_agent_types_identical_requested_text_only_once(monkeypatch):
    monkeypatch.setattr(agent_runtime, "capture_screen", lambda: "fake-image")
    executed = []
    monkeypatch.setattr(agent_runtime, "execute_action",
                        lambda action: executed.append(action) or {"status": "typed", "characters": len(action["text"])})
    controller = agent_runtime.AgentController("http://127.0.0.1:11434", "qwen2.5vl:3b")
    plans = iter([
        {"action": {"type": "type", "text": "Open Notepad and type this once."}, "reason": "Enter the user request."},
        {"action": {"type": "type", "text": "Open Notepad and type this once."}, "reason": "Repeat the request."},
        {"action": {"type": "finish"}, "reason": "Done."},
    ])
    monkeypatch.setattr(controller, "_plan", lambda screenshot: next(plans))
    controller._run()
    assert executed == [{"type": "type", "text": "Open Notepad and type this once."}]
    assert controller.status()["state"] == "completed"
    assert controller.status()["last_action"]["result"]["status"] == "duplicate_text_suppressed"

@pytest.mark.parametrize("task,application,expected", [
    ("Open Notepad and type Hello, this is LAZY.", "notepad", "Hello, this is LAZY."),
    ('Please open notepad and type "Hello once."', "notepad", "Hello once."),
])
def test_extract_simple_type_request(task, application, expected):
    assert agent_runtime.extract_simple_type_request(task, application) == expected

def test_extract_simple_type_request_rejects_mismatched_or_non_ascii():
    assert agent_runtime.extract_simple_type_request("Open Paint and type hello", "notepad") is None
    assert agent_runtime.extract_simple_type_request("Open Notepad and type café", "notepad") is None

def test_agent_directly_launches_and_types_explicit_notepad_request(monkeypatch):
    executed = []
    monkeypatch.setattr(agent_runtime, "execute_action",
                        lambda action: executed.append(action) or {"status": "launched" if action["type"] == "launch" else "typed", "characters": len(action.get("text", ""))})
    controller = agent_runtime.AgentController("http://127.0.0.1:11434", "qwen2.5vl:3b")
    monkeypatch.setattr(controller, "_plan", lambda screenshot: (_ for _ in ()).throw(AssertionError("Explicit launch must not depend on vision planning.")))
    monkeypatch.setattr(controller._stop, "wait", lambda timeout: False)
    controller._task = "Open Notepad and type Hello, this is LAZY testing."
    controller._run()
    assert executed == [
        {"type": "launch", "application": "notepad"},
        {"type": "type", "text": "Hello, this is LAZY testing."},
    ]
    assert controller.status()["state"] == "completed"
    assert controller.status()["steps"] == 2


def test_agent_directly_launches_notepad_without_typing(monkeypatch):
    executed = []
    monkeypatch.setattr(agent_runtime, "execute_action",
                        lambda action: executed.append(action) or {"status": "launched"})
    controller = agent_runtime.AgentController("http://127.0.0.1:11434", "qwen2.5vl:3b")
    monkeypatch.setattr(controller, "_plan", lambda screenshot: (_ for _ in ()).throw(AssertionError("Explicit launch must not depend on vision planning.")))
    controller._task = "Please open Notepad."
    controller._run()
    assert executed == [{"type": "launch", "application": "notepad"}]
    assert controller.status()["state"] == "completed"
    assert controller.status()["steps"] == 1


@pytest.mark.parametrize("task,expected_query", [
    ("open up blade in chrome that the movie blade a picture of it at least", "blade movie"),
    ("Please open The Matrix in Google Chrome and show me an image", "The+Matrix+movie"),
    ("open up Blade Runner in chrome and find a photo", "Blade+Runner+movie"),
])
def test_extract_chrome_image_request_builds_fixed_google_images_url(task, expected_query):
    from urllib.parse import quote_plus
    url = agent_runtime.extract_chrome_image_request(task)
    assert url == "https://www.google.com/search?tbm=isch&q=" + quote_plus(expected_query.replace("+", " "))


def test_extract_chrome_image_request_rejects_non_image_or_non_chrome_tasks():
    assert agent_runtime.extract_chrome_image_request("Open Blade in Chrome") is None
    assert agent_runtime.extract_chrome_image_request("Open Blade in Firefox and show a picture") is None
    assert agent_runtime.extract_chrome_image_request("Open Terminal and show a picture") is None


def test_agent_directly_opens_movie_images_in_approved_chrome(monkeypatch):
    executed = []
    monkeypatch.setattr(
        agent_runtime,
        "execute_action",
        lambda action: executed.append(action) or {
            "status": {
                "launch_search": "search_launched",
                "hotkey": "shortcut_pressed",
                "type": "typed",
                "press": "key_pressed",
            }[action["type"]]
        },
    )
    controller = agent_runtime.AgentController("http://127.0.0.1:11434", "qwen2.5vl:3b")
    monkeypatch.setattr(controller, "_plan", lambda screenshot: (_ for _ in ()).throw(
        AssertionError("Recognized Chrome image requests must bypass vision planning.")
    ))
    monkeypatch.setattr(controller._stop, "wait", lambda timeout: False)
    controller._task = "open up blade in chrome that the movie blade a picture of it at least"
    controller._run()
    assert executed == [
        {"type": "launch_search", "application": "Google Chrome"},
        {"type": "hotkey", "text": "ctrl+l"},
        {"type": "type", "text": "https://www.google.com/search?tbm=isch&q=blade+movie"},
        {"type": "press", "key": "enter"},
    ]
    assert controller.status()["state"] == "completed"
    assert controller.status()["steps"] == 4



@pytest.mark.parametrize("task,expected_query", [
    ("open chrome and search for cats", "cats"),
    ("Please open Google Chrome and search for baby cats.", "baby cats"),
    ("Open up Chrome and search for the best local weather.", "the best local weather"),
])
def test_extract_chrome_search_request_returns_only_search_terms(task, expected_query):
    assert agent_runtime.extract_chrome_search_request(task) == expected_query


def test_extract_chrome_search_request_rejects_other_or_unsafe_tasks():
    assert agent_runtime.extract_chrome_search_request("Open Chrome") is None
    assert agent_runtime.extract_chrome_search_request("Search for cats in Firefox") is None
    assert agent_runtime.extract_chrome_search_request("Open Terminal and search for cats") is None


def test_agent_directly_runs_explicit_chrome_search_instead_of_single_vision_click(monkeypatch):
    executed = []
    monkeypatch.setattr(
        agent_runtime,
        "execute_action",
        lambda action: executed.append(action) or {
            "status": {
                "launch_search": "search_launched",
                "hotkey": "shortcut_pressed",
                "type": "typed",
                "press": "key_pressed",
            }[action["type"]]
        },
    )
    controller = agent_runtime.AgentController("http://127.0.0.1:11434", "qwen2.5vl:3b")
    monkeypatch.setattr(controller, "_plan", lambda screenshot: (_ for _ in ()).throw(
        AssertionError("Explicit Chrome search must not rely on a single vision action.")
    ))
    monkeypatch.setattr(controller._stop, "wait", lambda timeout: False)
    controller._task = "open chrome and search for cats"
    controller._run()
    assert executed == [
        {"type": "launch_search", "application": "Google Chrome"},
        {"type": "hotkey", "text": "ctrl+l"},
        {"type": "type", "text": "cats"},
        {"type": "press", "key": "enter"},
    ]
    assert controller.status()["state"] == "completed"
    assert controller.status()["steps"] == 4
    assert controller.status()["last_action"]["result"]["status"] == "key_pressed"


def test_extract_simple_open_request_is_narrow_and_validated():
    assert agent_runtime.extract_simple_open_request("Open Notepad") == ("notepad", None)
    assert agent_runtime.extract_simple_open_request("Please open Notepad and type Hello.") == ("notepad", "Hello.")
    assert agent_runtime.extract_simple_open_request("Open Terminal") == ("Terminal", None)
    assert agent_runtime.extract_simple_open_request("Open Notepad and type café") is None


@pytest.mark.parametrize("task,expected", [
    (
        'Open up the Notepad application on my pc, and paste the following text: "Brew how are you? Was it a test?\'"',
        ("notepad", "Brew how are you? Was it a test?'"),
    ),
    ("Please open Notepad and type Hello once.", ("notepad", "Hello once.")),
    ('Open the Notepad app, paste "Keep the apostrophe\'s punctuation!"', ("notepad", "Keep the apostrophe's punctuation!")),
    ("Open up Calculator on my computer.", ("calculator", None)),
    ("Open File Explorer", ("file explorer", None)),
])
def test_extract_simple_open_request_supports_natural_language_and_exact_quoted_text(task, expected):
    assert agent_runtime.extract_simple_open_request(task) == expected


def test_agent_directly_handles_natural_language_notepad_paste_once(monkeypatch):
    executed = []
    monkeypatch.setattr(
        agent_runtime,
        "execute_action",
        lambda action: executed.append(action) or {
            "status": "launched" if action["type"] == "launch" else "typed",
            "characters": len(action.get("text", "")),
        },
    )
    controller = agent_runtime.AgentController("http://127.0.0.1:11434", "qwen2.5vl:3b")
    monkeypatch.setattr(
        controller,
        "_plan",
        lambda screenshot: (_ for _ in ()).throw(
            AssertionError("Recognized explicit requests must bypass vision planning.")
        ),
    )
    monkeypatch.setattr(controller._stop, "wait", lambda timeout: False)
    controller._task = 'Open up the Notepad application on my pc, and paste the following text: "Brew how are you? Was it a test?\'"'
    controller._run()
    assert executed == [
        {"type": "launch", "application": "notepad"},
        {"type": "type", "text": "Brew how are you? Was it a test?'"},
    ]
    assert controller.status()["state"] == "completed"
    assert controller.status()["steps"] == 2


@pytest.mark.parametrize("task,expected_query", [
    ("open chrome and show me a picture of a rabbit", "rabbit"),
    ("Please open Google Chrome and show me an image of a red fox.", "red+fox"),
    ("open Chrome and find photos of baby elephants", "baby+elephants"),
    ("open chrome and show me a picture of Blade the movie", "Blade+the+movie"),
])
def test_extract_chrome_image_request_supports_chrome_first_natural_language(task, expected_query):
    url = agent_runtime.extract_chrome_image_request(task)
    assert url == "https://www.google.com/search?tbm=isch&q=" + expected_query


def test_agent_directly_opens_chrome_for_picture_request(monkeypatch):
    executed = []
    monkeypatch.setattr(
        agent_runtime,
        "execute_action",
        lambda action: executed.append(action) or {
            "status": {
                "launch_search": "search_launched",
                "hotkey": "shortcut_pressed",
                "type": "typed",
                "press": "key_pressed",
            }[action["type"]]
        },
    )
    controller = agent_runtime.AgentController("http://127.0.0.1:11434", "qwen2.5vl:3b")
    monkeypatch.setattr(controller, "_plan", lambda screenshot: (_ for _ in ()).throw(
        AssertionError("Recognized Chrome picture requests must bypass vision planning.")
    ))
    monkeypatch.setattr(controller._stop, "wait", lambda timeout: False)
    controller._task = "open chrome and show me a picture of a rabbit"
    controller._run()
    assert executed == [
        {"type": "launch_search", "application": "Google Chrome"},
        {"type": "hotkey", "text": "ctrl+l"},
        {"type": "type", "text": "https://www.google.com/search?tbm=isch&q=rabbit"},
        {"type": "press", "key": "enter"},
    ]
    assert controller.status()["state"] == "completed"
    assert controller.status()["steps"] == 4


def test_agent_rejects_vision_attempt_to_type_entire_task(monkeypatch):
    monkeypatch.setattr(agent_runtime, "capture_screen", lambda: "fake-image")
    executed = []
    monkeypatch.setattr(agent_runtime, "execute_action",
                        lambda action: executed.append(action) or {"status": "typed"})
    controller = agent_runtime.AgentController("http://127.0.0.1:11434", "qwen2.5vl:3b")
    controller._task = "Please use the desktop to find a picture of a rabbit."
    monkeypatch.setattr(controller, "_plan", lambda screenshot: {
        "action": {"type": "type", "text": controller._task},
        "reason": "Incorrectly type the entire prompt.",
    })
    controller._run()
    assert executed == []
    assert controller.status()["state"] == "error"
    assert controller.status()["last_action"]["result"]["status"] == "task_text_rejected"


def test_extract_simple_open_request_supports_steam():
    assert agent_runtime.extract_simple_open_request("open Steam") == ("Steam", None)
    assert agent_runtime.extract_simple_open_request("the can you open up steam") == ("Steam", None)
    assert agent_runtime.extract_simple_open_request("Please open up the Steam application.") == ("Steam", None)


def test_agent_directly_launches_steam_without_vision_planning(monkeypatch):
    executed = []
    monkeypatch.setattr(agent_runtime, "execute_action",
                        lambda action: executed.append(action) or {"status": "search_launched", "application": "Steam"})
    controller = agent_runtime.AgentController("http://127.0.0.1:11434", "qwen2.5vl:3b")
    monkeypatch.setattr(controller, "_plan", lambda screenshot: (_ for _ in ()).throw(
        AssertionError("Explicit Steam launch must not depend on vision planning.")
    ))
    controller._task = "the can you open up steam"
    controller._run()
    assert executed == [{"type": "launch", "application": "Steam"}]
    assert controller.status()["state"] == "completed"
    assert controller.status()["steps"] == 1

def test_extract_simple_open_request_accepts_generic_apps_and_exe_paths():
    assert agent_runtime.extract_simple_open_request("Open Steam") == ("Steam", None)
    assert agent_runtime.extract_simple_open_request("Can you open up Windows Settings?") == ("Windows Settings", None)
    assert agent_runtime.extract_simple_open_request('Open "C:\\Tools\\My App\\MyApp.exe"') == (r"C:\Tools\My App\MyApp.exe", None)


def test_extract_simple_open_request_accepts_bare_exe_name():
    assert agent_runtime.extract_simple_open_request("Open notepad.exe") == ("notepad.exe", None)
    assert agent_runtime.extract_simple_open_request("Please open cmd.exe") == ("cmd.exe", None)


def test_agent_waits_for_notepad_and_checks_text_entry_result(monkeypatch):
    executed = []
    waits = []
    monkeypatch.setattr(agent_runtime, "execute_action", lambda action: executed.append(action) or (
        {"status": "launched", "application": r"C:\\Windows\\System32\\notepad.exe"}
        if action["type"] == "launch" else {"status": "typed", "characters": len(action["text"])}
    ))
    controller = agent_runtime.AgentController("http://127.0.0.1:11434", "qwen2.5vl:3b")
    monkeypatch.setattr(controller._stop, "wait", lambda seconds: waits.append(seconds) or False)
    controller._task = "open notepad and type 'my guy'"
    controller._run()
    assert executed == [
        {"type": "launch", "application": "notepad"},
        {"type": "type", "text": "my guy"},
    ]
    assert waits == [1.0]
    assert controller.status()["state"] == "completed"
    assert controller.status()["last_action"]["result"]["status"] == "typed"


def test_agent_reports_failed_text_entry_instead_of_claiming_success(monkeypatch):
    monkeypatch.setattr(agent_runtime, "execute_action", lambda action: (
        {"status": "launched"} if action["type"] == "launch" else {"status": "error"}
    ))
    controller = agent_runtime.AgentController("http://127.0.0.1:11434", "qwen2.5vl:3b")
    monkeypatch.setattr(controller._stop, "wait", lambda seconds: False)
    controller._task = "open notepad and type 'my guy'"
    controller._run()
    assert controller.status()["state"] == "error"
    assert "Could not enter the requested text" in controller.status()["error"]
