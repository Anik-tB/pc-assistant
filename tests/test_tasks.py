import json
import time

import pytest

from modules.system_monitor import AlertWatcher
from modules.tools import ToolError
from utils.settings import SettingsError, load_settings


def test_times_are_checked(make):
    scheduler = make().scheduler
    for kind, value in (("interval", "5"), ("interval", "x"), ("cron", "61 * * * *"), ("once", "1000"), ("never", "1")):
        with pytest.raises(ToolError):
            scheduler.add("x", "status", kind, value)
    assert scheduler.list() == []


def test_tasks_survive_a_restart(make):
    first = make()
    first.scheduler.start()
    task = first.scheduler.add("Morning", "status", "cron", "0 7 * * *")
    assert first.scheduler.list()[0]["next_run"] > time.time()
    second = make()
    second.scheduler.start()
    assert second.scheduler.list()[0]["next_run"] > time.time()
    second.scheduler.enable(task["id"], False)
    assert second.scheduler.list()[0]["next_run"] is None
    second.scheduler.delete(task["id"])
    with pytest.raises(ToolError):
        second.scheduler.delete(task["id"])


def test_reminder_runs_once(make):
    assistant = make()
    assistant.scheduler.start()
    assistant.scheduler.remind(0.005, "drink; reboot")
    for _ in range(50):
        if assistant.scheduler.list()[0]["last_run"]:
            break
        time.sleep(0.1)
    time.sleep(0.1)
    assert assistant.system.done == [["notify-send", "--app-name=PC Assistant", "--", "PC Assistant", "drink; reboot"]]
    assert assistant.scheduler.list()[0]["enabled"] is False


def test_unattended_needs_an_approval_and_a_fixed_command(make):
    assistant = make({"action": "tool", "name": "shutdown", "parameters": {}}, {"action": "answer", "text": "The PC is off"})
    result = assistant.run_unattended("shutdown", approved=False)
    assert not result["success"] and "permission" in result["message"]
    result = assistant.run_unattended("make sure that the computer is off tonight", approved=True)
    assert not result["success"] and assistant.system.done == []
    # "open x" is a fixed command. When there is no x, the AI must not take over with the approval
    assistant.ai.steps = [{"action": "tool", "name": "shutdown", "parameters": {}}]
    assert not assistant.run_unattended("open nonsense", approved=True)["success"] and assistant.system.done == []
    assert assistant.run_unattended("shutdown", approved=True)["success"]
    assert assistant.system.done == [["shutdown", "-h", "now"]]


def test_alerts_once_until_the_problem_was_gone():
    seen = []
    watcher = AlertWatcher({"cpu_temp": 85, "battery_percent": 15}, lambda key, text: seen.append(key))
    base = {"cpu_temp": 50, "ram_percent": 99, "disk_percent": 1, "battery_percent": None, "battery_charging": None}
    for temp in (50, 86, 90, 84, 86, 70, 88):
        watcher.check({**base, "cpu_temp": temp})
    assert seen == ["cpu_temp", "cpu_temp"]
    for level, charging in ((14, False), (13, False), (14, True), (12, False)):
        watcher.check({**base, "battery_percent": level, "battery_charging": charging})
    assert seen.count("battery") == 2


def test_plugins(make, answer, tmp_path):
    folder = tmp_path / "plugins"
    folder.mkdir()
    (folder / "old_plugin.py").write_text(
        "from modules.plugin_manager import PluginBase\nclass Old(PluginBase):\n name='Old'\n"
        " def register_commands(self): return {'hello': self.hello}\n"
        " def hello(self, params):\n  'Greets'\n  return {'success': True, 'message': 'Hi ' + params['who']}\n")
    (folder / "broken_plugin.py").write_text("import does_not_exist")
    (folder / "clash_plugin.py").write_text(
        "from modules.plugin_manager import PluginBase, Tool\nclass P(PluginBase):\n"
        " def tools(self): return [Tool('fine','',lambda: 1), Tool('shutdown','',lambda: 1)]\n")
    assistant = make({"action": "tool", "name": "hello", "parameters": {"who": "Mina"}}, {"action": "answer", "text": "ok"})
    states = {s["key"]: s for s in assistant.plugins.state}
    assert states["media"]["active"] and not states["email"]["active"] and "imap_host" in states["email"]["reason"]
    assistant.plugins._folder = folder
    assistant.plugins.load_all()
    states = {s["key"]: s for s in assistant.plugins.state}
    assert states["old"]["active"] and "does_not_exist" in states["broken"]["reason"] and not states["clash"]["active"]
    assert assistant.registry.get("fine") is None and assistant.registry.get("shutdown").source == "core"
    _, questions = answer(assistant, "greet Mina for me")
    assert questions == ["Hello (params: {'who': 'Mina'})"] and "Hi Mina" in assistant.ai.seen[1][-1]["content"]


def test_settings(tmp_path):
    file = tmp_path / "config.json"
    file.write_text(json.dumps({"ai": {"provider": "gemini", "api_key": "x"}, "gemini": {"api_key": "g", "model": "m"},
                                "file_scanner": {"max_results": 7}}))
    config = load_settings(str(file), {"PC_ASSISTANT_PORT": "9000", "PC_ASSISTANT_EMAIL_PASSWORD": "p"})
    assert config["ai"]["api_key"] == "g" and config["ai"]["model"] == "m" and config["files"]["max_results"] == 7
    assert config["web"]["port"] == 9000 and config["plugins"]["email"]["password"] == "p"
    file.write_text(json.dumps({"ai": {"provider": "openai", "api_key": "your-openai-api-key-here"}}))
    assert load_settings(str(file), {})["ai"]["api_key"] == ""
    for text in ("{", "[]", '{"ai": 5}'):
        file.write_text(text)
        with pytest.raises(SettingsError):
            load_settings(str(file), {})


def test_wake_word():
    from modules.voice_controller import command_after
    assert command_after("hey assistant", "Hey Assistant, open Chrome.") == "open Chrome"
    assert command_after("hey assistant", "hey assistant") == ""
    assert command_after("hey assistant", "open chrome") is None
