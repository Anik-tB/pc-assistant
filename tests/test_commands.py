import pytest

from modules.offline_commands import parse


@pytest.mark.parametrize("text, expected", [
    ("Status?", ("system_info", {})),
    ("show my disk usage", ("system_info", {})),
    ("please open Chrome", ("open_app", {"app_name": "Chrome"})),
    ("chrome kholo", ("open_app", {"app_name": "chrome"})),
    ("firefox bondho koro", ("close_app", {"app_name": "firefox"})),
    ("open github.com/anthropics", ("open_url", {"url": "github.com/anthropics"})),
    ("search for best tea in Sylhet", ("web_search", {"query": "best tea in Sylhet"})),
    ("find all pdf files in Downloads", ("find_files", {"extension": "pdf", "path": "Downloads"})),
    ("find *.mp3 files", ("find_files", {"extension": "mp3"})),
    ("find budget", ("find_files", {"name": "budget"})),
    ("shutdown", ("shutdown", {})),
    ("shut down the pc in 2 hours", ("shutdown", {"delay_minutes": 120})),
    ("restart in 30 seconds", ("restart", {"delay_minutes": 1})),
    ("pc bondho koro", ("shutdown", {})),
    ("cancel the shutdown", ("cancel_shutdown", {})),
    ("volume 40%", ("set_volume", {"percent": 40})),
    ("kill 4711", ("end_process", {"pid": 4711})),
    ("remind me in 20 minutes to drink water", ("remind", {"minutes": 20, "text": "drink water"})),
    ("run routine work mode", ("run_routine", {"name": "work mode"})),
])
def test_understood(text, expected):
    assert parse(text) == expected


@pytest.mark.parametrize("text", [
    "do not shutdown", "why did the shutdown fail", "open the pod bay doors; rm -rf /", "what is the weather like",
    "how do I restart nginx", "open $(reboot)", "open a && b",
])
def test_left_to_the_ai(text):
    assert parse(text) is None


def test_open_and_run_in_a_known_program(make, answer):
    assistant = make()
    result, questions = answer(assistant, "open chrome")
    assert result["success"] and not questions
    assert assistant.system.done == [["/usr/bin/google-chrome-stable"]]
    result, _ = answer(assistant, "open nonsense")
    assert not result["success"] and "no program" in result["message"]


def test_dangerous_things_ask_first(make, answer):
    assistant = make()
    for text in ("shutdown in 5 minutes", "restart", "sleep", "close chrome", "kill 5001", "tidy Downloads"):
        result, questions = answer(assistant, text, agree=False)
        assert len(questions) == 1 and not result["success"], text
    assert assistant.system.done == [] and not any(p.ended for p in assistant.processes.running)
    answer(assistant, "shutdown in 5 minutes")
    answer(assistant, "cancel shutdown")
    assert assistant.system.done == [["shutdown", "-h", "+5"], ["shutdown", "-c"]]


def test_close_ends_only_the_exact_program(make, answer):
    assistant = make()
    assert answer(assistant, "close chrome")[0]["success"]
    assert [p.pid for p in assistant.processes.running if p.ended] == [5001, 5002]
    assert not answer(assistant, "kill 900")[0]["success"]
    assert not answer(assistant, "close systemd")[0]["success"]


def test_unknown_without_ai_shows_help(make, answer):
    result, _ = answer(make(), "write a poem")
    assert not result["success"] and "No AI is set up" in result["message"] and "volume 40" in result["message"]


def test_media_on_all_systems(make, answer):
    linux, mac = make(), make(system="darwin")
    assert answer(linux, "volume 40")[0]["success"]
    assert linux.system.done[-1] == ["wpctl", "set-volume", "@DEFAULT_AUDIO_SINK@", "40%"]
    assert not answer(linux, "volume 400")[0]["success"]
    answer(mac, "volume 40")
    assert mac.system.done[-1] == ["osascript", "-e", "set volume output volume 40"]


def test_windows_commands_have_no_shell_characters(make, answer):
    assistant = make(system="windows")
    answer(assistant, "open some tool")
    assert assistant.system.done == [["cmd", "/c", "start", "", "some tool"]]
    answer(assistant, "restart in 2 minutes")
    assert assistant.system.done[-1] == ["shutdown", "/r", "/t", "120"]


def test_routines(make, answer):
    assistant = make()
    assistant.save_routine("Work", ["open vscode", "volume 20", "sleep"])
    result, questions = answer(assistant, "run routine work", agree=False)
    assert questions == ["Put the computer to sleep?"] and not result["success"]
    assert ["/usr/bin/code"] in assistant.system.done
    assert [line[0] for line in result["message"].splitlines()] == ["✓", "✓", "✗"]
    for name, steps in (("a/b", ["status"]), ("a", []), ("a", ["run routine Work"])):
        with pytest.raises(Exception):
            assistant.save_routine(name, steps)


def test_history(make, answer):
    assistant = make()
    answer(assistant, "status")
    answer(assistant, "open nonsense")
    first, second = assistant.store.history()
    assert (first["command"], first["success"], second["success"]) == ("open nonsense", False, True)
    assert first["actions"][0]["tool"] == "open_app"
    assert len(assistant.store.history(search="nons")) == 1 and assistant.store.history(search="%") == []
