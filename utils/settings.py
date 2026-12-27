"""Settings: defaults, then config.json, then environment variables."""

import copy
import json
import os
from pathlib import Path
from typing import Any, Dict, Optional

ROOT = Path(__file__).resolve().parent.parent

DEFAULTS: Dict[str, Any] = {
    "ai": {"provider": "none", "api_key": "", "model": "", "base_url": "", "timeout_seconds": 60, "max_steps": 8},
    "files": {
        "allowed_dirs": ["~"],
        "excluded_dirs": ["node_modules", ".git", "AppData", "Windows", "__pycache__", ".cache"],
        "max_results": 200,
    },
    "alerts": {"enabled": True, "cpu_temp": 88, "ram_percent": 92, "disk_percent": 92, "battery_percent": 15},
    "web": {"host": "127.0.0.1", "port": 8000, "token": "", "allowed_hosts": []},
    "data_dir": "data",
    "plugins": {"enabled": True, "email": {}, "home_assistant": {}},
    "voice": {"wake_word": "hey assistant", "language": "en-US"},
}

# environment variable -> place in the settings
ENVIRONMENT = {
    "PC_ASSISTANT_AI_PROVIDER": ("ai", "provider"),
    "PC_ASSISTANT_AI_KEY": ("ai", "api_key"),
    "PC_ASSISTANT_AI_MODEL": ("ai", "model"),
    "PC_ASSISTANT_AI_URL": ("ai", "base_url"),
    "PC_ASSISTANT_WEB_TOKEN": ("web", "token"),
    "PC_ASSISTANT_HOST": ("web", "host"),
    "PC_ASSISTANT_PORT": ("web", "port"),
    "PC_ASSISTANT_DATA_DIR": ("data_dir",),
    "PC_ASSISTANT_EMAIL_PASSWORD": ("plugins", "email", "password"),
    "PC_ASSISTANT_HOME_ASSISTANT_TOKEN": ("plugins", "home_assistant", "token"),
}


class SettingsError(Exception):
    """The settings cannot be used; the text is meant for the user."""


def _merge(base: Dict[str, Any], extra: Dict[str, Any], where: str = "") -> None:
    for key, value in extra.items():
        if isinstance(base.get(key), dict):
            if not isinstance(value, dict):
                raise SettingsError(f"config.json: '{where}{key}' has to be an object")
            _merge(base[key], value, f"{where}{key}.")
        else:
            base[key] = value


def _use_old_names(config: Dict[str, Any], loaded: Dict[str, Any]) -> None:
    """config.json files of version 2 keep working."""
    provider = config["ai"]["provider"]
    old = loaded.get(provider) if provider in ("gemini", "ollama") else None
    if isinstance(old, dict):
        for new, name in (("api_key", "api_key"), ("model", "model"), ("base_url", "url")):
            if old.get(name):
                config["ai"][new] = old[name]
    for name in ("excluded_dirs", "max_results"):
        if name in loaded.get("file_scanner", {}):
            config["files"][name] = loaded["file_scanner"][name]
    if config["ai"]["provider"] != "ollama" and str(config["ai"]["api_key"]).startswith("your-"):
        config["ai"]["api_key"] = ""


def load_settings(path: Optional[str] = None, environ: Optional[Dict[str, str]] = None) -> Dict[str, Any]:
    """config.json is optional: without it everything except the AI works."""
    environ = os.environ if environ is None else environ
    config = copy.deepcopy(DEFAULTS)
    file = Path(path) if path else ROOT / "config.json"
    loaded: Dict[str, Any] = {}
    if file.exists():
        try:
            loaded = json.loads(file.read_text(encoding="utf-8"))
        except ValueError as e:
            raise SettingsError(f"{file} is not valid JSON: {e}") from None
        if not isinstance(loaded, dict):
            raise SettingsError(f"{file} has to contain an object")
        _merge(config, loaded)
    elif path:
        raise SettingsError(f"{file} does not exist")
    _use_old_names(config, loaded)
    for name, place in ENVIRONMENT.items():
        if environ.get(name):
            target = config
            for part in place[:-1]:
                target = target[part]
            target[place[-1]] = environ[name]
    try:
        config["web"]["port"] = int(config["web"]["port"])
    except (TypeError, ValueError):
        raise SettingsError("web.port has to be a number") from None
    data = Path(config["data_dir"]).expanduser()
    config["data_dir"] = str(data if data.is_absolute() else ROOT / data)
    return config


def data_dir(config: Dict[str, Any]) -> Path:
    path = Path(config["data_dir"])
    path.mkdir(parents=True, exist_ok=True)
    try:
        path.chmod(0o700)
    except OSError:
        pass
    return path
