import importlib.util
from email.message import EmailMessage
from pathlib import Path

import pytest

from modules.tools import ToolError


def load(name):
    file = Path(__file__).parent.parent / "plugins" / f"{name}_plugin.py"
    spec = importlib.util.spec_from_file_location(name, file)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def house(monkeypatch):
    module = load("home_assistant")
    calls = []
    states = [("light.desk", "Desk Lamp", "off"), ("light.desk_2", "Desk Lamp Two", "on"), ("lock.door", "Door", "locked"),
              ("scene.movie", "Movie night", "x")]

    class Answer:
        status_code = 200

        def raise_for_status(self):
            pass

        def json(self):
            return [{"entity_id": i, "state": s, "attributes": {"friendly_name": n}} for i, n, s in states]

    monkeypatch.setattr(module.requests, "request", lambda method, url, **o: calls.append((method, url, o["json"])) or Answer())
    plugin = module.HomeAssistantPlugin({"url": "http://ha.local:8123/", "token": "t"})
    assert plugin.initialize()
    plugin.calls = calls
    return plugin


def test_home_assistant(house):
    assert house.switch("desk lamp", "turn_on") == "Desk Lamp is on"
    assert house.calls[-1] == ("POST", "http://ha.local:8123/api/services/light/turn_on", {"entity_id": "light.desk"})
    house.switch("movie-night", "turn_on", ("scene",))
    assert house.calls[-1][2] == {"entity_id": "scene.movie"}
    for name in ("desk", "door", ""):  # two match, not allowed, nothing said
        with pytest.raises(ToolError):
            house.switch(name, "turn_on")


SETTINGS = {"address": "me@example.com", "password": "p", "imap_host": "imap.example.com", "smtp_host": "smtp.example.com"}


def test_send_email(monkeypatch):
    module = load("email")
    sent = []

    class Server:
        def __init__(self, host, port, **_):
            sent.append((host, port))

        def __enter__(self):
            return self

        def __exit__(self, *_):
            pass

        def login(self, *_):
            pass

        def send_message(self, message):
            sent.append(message)

    monkeypatch.setattr(module.smtplib, "SMTP_SSL", Server)
    plugin = module.EmailPlugin(dict(SETTINGS))
    assert plugin.initialize()
    plugin.send("mina@example.com", "Hi\nBcc: other@example.com", "Text")
    assert sent[0] == ("smtp.example.com", 465)
    assert sent[1]["Subject"] == "Hi Bcc: other@example.com" and sent[1]["Bcc"] is None
    with pytest.raises(ToolError):
        plugin.send("a@example.com, b@example.com", "x", "y")
    assert next(t for t in plugin.tools() if t.name == "send_email").confirm is True


def test_email_summary():
    message = EmailMessage()
    message["From"], message["Subject"] = "Mina <mina@example.com>", "Tea?"
    message.set_content("Tomorrow\n\nat  four")
    message.add_alternative("<b>Tomorrow</b>", subtype="html")
    text = load("email").EmailPlugin._summary(message.as_bytes())
    assert text == "From: Mina <mina@example.com>\nSubject: Tea?\nTomorrow at four"
    assert load("email").EmailPlugin._summary(b"broken").startswith("From: None")
