"""
Plugins: files called *_plugin.py in the folder plugins, with one class made from PluginBase.
"""

import importlib.util
import inspect
import logging
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

from .tools import Param, Tool, ToolError, ToolRegistry

logger = logging.getLogger("pc_assistant")


class PluginBase:
    name = "Unknown plugin"
    version = "1.0.0"
    author = ""
    description = ""

    def __init__(self, config: Optional[Dict[str, Any]] = None, assistant: Any = None) -> None:
        self.config = config or {}
        self.assistant = assistant  # gives access to .system, .files, .ai

    def initialize(self) -> bool:
        """False: the plugin is not used. set self.reason to say why."""
        return True

    def tools(self) -> List[Tool]:
        return []

    def register_commands(self) -> Dict[str, Callable[[Dict[str, Any]], Any]]:
        """The way of version 2: functions that take a dictionary. The user is always asked before they run."""
        return {}

    def shutdown(self) -> None:
        pass


class PluginManager:
    def __init__(self, registry: ToolRegistry, settings: Dict[str, Any], assistant: Any = None,
                 folder: Optional[Path] = None) -> None:
        self._registry, self._settings, self._assistant = registry, settings, assistant
        self._folder = folder or Path(__file__).resolve().parent.parent / "plugins"
        self._loaded: Dict[str, PluginBase] = {}
        self.state: List[Dict[str, Any]] = []

    def load_all(self) -> None:
        for name in self._loaded:
            self._registry.remove_source(name)
            self._stop(self._loaded[name])
        self._loaded, self.state = {}, []
        if not self._settings.get("enabled", True):
            return
        for file in sorted(self._folder.glob("*_plugin.py")):
            self._load(file)

    @staticmethod
    def _stop(plugin: PluginBase) -> None:
        try:
            plugin.shutdown()
        except Exception:
            logger.exception("Plugin %s did not stop", plugin.name)

    def _load(self, file: Path) -> None:
        key = file.stem[: -len("_plugin")]
        info: Dict[str, Any] = {"key": key, "name": key, "description": "", "active": False, "reason": "", "tools": []}
        self.state.append(info)
        try:
            spec = importlib.util.spec_from_file_location(f"pc_assistant_plugin_{key}", file)
            module = importlib.util.module_from_spec(spec)  # type: ignore[arg-type]
            spec.loader.exec_module(module)  # type: ignore[union-attr]
            kind = next((c for _, c in inspect.getmembers(module, inspect.isclass)
                         if issubclass(c, PluginBase) and c.__module__ == module.__name__), None)
            if kind is None:
                info["reason"] = "There is no class made from PluginBase in it"
                return
            plugin = kind(self._settings.get(key) or {}, self._assistant)
            info.update(name=plugin.name, description=plugin.description)
            if not plugin.initialize():
                info["reason"] = getattr(plugin, "reason", "") or "Not set up"
                return
            tools = list(plugin.tools())
            for name, function in plugin.register_commands().items():
                tools.append(self._old_command(name, function))
            for tool in tools:
                tool.source = key
            self._registry.add(*tools)
            self._loaded[key] = plugin
            info.update(active=True, tools=[t.name for t in tools])
        except Exception as e:  # one broken plugin must not stop the others
            self._registry.remove_source(key)
            info["reason"] = f"{type(e).__name__}: {e}"
            logger.exception("Plugin %s could not be loaded", key)

    @staticmethod
    def _old_command(name: str, function: Callable[[Dict[str, Any]], Any]) -> Tool:
        def check(given: Any) -> Dict[str, Any]:
            if given is not None and not isinstance(given, dict):
                raise ToolError("Parameters have to be an object")
            return {"params": dict(given or {})}

        text = inspect.getdoc(function) or f"Command {name}"
        tool = Tool(name, text, lambda **kw: function(kw["params"]), {}, confirm=True)
        tool.check = check  # type: ignore[method-assign]
        return tool


__all__ = ["PluginBase", "PluginManager", "Param", "Tool", "ToolError"]
