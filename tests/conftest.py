"""No test touches this computer: programs, power, processes and the trash are replaced."""

import copy
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from modules.ai_client import AIClient  # noqa: E402
from modules.command_processor import CommandProcessor  # noqa: E402
from modules.file_tools import FileTools  # noqa: E402
from modules.system_actions import SystemActions  # noqa: E402
from modules.system_monitor import ProcessControl  # noqa: E402
from utils.settings import DEFAULTS  # noqa: E402


class FakeSystem(SystemActions):
    installed = {"google-chrome-stable", "firefox", "code", "wpctl", "playerctl"}

    def __init__(self, system="linux"):
        self.done = []
        super().__init__(system, run=lambda args, **_: self.done.append(args) or "", launch=self.done.append,
                         which=lambda name: f"/usr/bin/{name}" if name in self.installed else None)

    def _desktop_entry(self, name):
        return None

    def open_path(self, path):
        self.done.append(["open", path])
        return f"Opened {path}"


class FakeProcess:
    def __init__(self, pid, name):
        self.pid, self._name, self.info, self.ended = pid, name, {"name": name}, False

    def name(self):
        return self._name


class FakeControl(ProcessControl):
    def __init__(self):
        self.running = [FakeProcess(5001, "chrome"), FakeProcess(5002, "chrome"), FakeProcess(5003, "chrome-helper"),
                        FakeProcess(900, "systemd")]
        super().__init__(iterate=lambda _: self.running, get=lambda pid: next(p for p in self.running if p.pid == pid))

    def _end(self, processes):
        for process in processes:
            process.ended = True
        return []


class ScriptedAI(AIClient):
    """Plays the steps of a model one after the other."""

    def __init__(self, config, steps):
        super().__init__({"ai": {**config["ai"], "provider": "ollama"}})
        self.steps, self.seen = list(steps), []

    def next_action(self, messages, tools):
        self.seen.append(copy.deepcopy(messages))
        return self.steps.pop(0)


@pytest.fixture
def home(tmp_path):
    folder = tmp_path / "home"
    (folder / "Downloads").mkdir(parents=True)
    return folder


@pytest.fixture
def config(tmp_path, home):
    settings = copy.deepcopy(DEFAULTS)
    settings["files"]["allowed_dirs"] = [str(home)]
    settings["data_dir"] = str(tmp_path / "data")
    return settings


@pytest.fixture
def make(config):
    """make(steps of the AI) -> assistant"""
    made = []

    def build(*steps, system="linux"):
        trash = []
        assistant = CommandProcessor(config, system=FakeSystem(system), processes=FakeControl(),
                                     files=FileTools(config, trash=trash.append),
                                     ai=ScriptedAI(config, steps) if steps else None)
        assistant.trash = trash
        made.append(assistant)
        return assistant

    yield build
    for assistant in made:
        assistant.close()


@pytest.fixture
def answer():
    """Runs a command and gives the same answer to every question. Returns the result and the questions."""

    def run(assistant, text, agree=True, **options):
        steps, questions, reply = assistant.run(text, **options), [], None
        while True:
            try:
                questions.append(steps.send(reply))
                reply = agree
            except StopIteration as end:
                return end.value, questions

    return run
