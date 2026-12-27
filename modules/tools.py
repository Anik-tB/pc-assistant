"""
What the assistant can do. Every action is a Tool with described parameters.

The AI only chooses a tool and its parameters. Whether the user is asked first is decided here, never by the AI.
"""

import inspect
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional, Union


class ToolError(Exception):
    """The action was not possible; the text is meant for the user."""


@dataclass
class Param:
    description: str
    type: str = "string"  # string, integer, number, boolean
    required: bool = True


@dataclass
class Tool:
    name: str
    description: str
    run: Callable[..., Any]
    params: Dict[str, Param] = field(default_factory=dict)
    # True: always ask. A function gets the parameters and the user's own words.
    confirm: Union[bool, Callable[[Dict[str, Any], str], bool]] = False
    # One sentence for the question, from the parameters
    summary: Optional[Callable[[Dict[str, Any]], str]] = None
    source: str = "core"

    def needs_confirmation(self, params: Dict[str, Any], user_text: str) -> bool:
        return self.confirm(params, user_text) if callable(self.confirm) else self.confirm

    def question(self, params: Dict[str, Any]) -> str:
        if self.summary:
            return self.summary(params)
        shown = ", ".join(f"{k}: {str(v)[:200]}" for k, v in params.items())
        return f"{self.name.replace('_', ' ').capitalize()}" + (f" ({shown})" if shown else "")

    def check(self, given: Any) -> Dict[str, Any]:
        """Parameters come from a language model or the network: check names and types."""
        if given is None:
            given = {}
        if not isinstance(given, dict):
            raise ToolError("Parameters have to be an object")
        result = {}
        for name, param in self.params.items():
            value = given.get(name)
            if value is None or value == "":
                if param.required:
                    raise ToolError(f"{self.name} needs '{name}' ({param.description})")
                continue
            try:
                if param.type == "integer":
                    if isinstance(value, bool) or float(value) != int(float(value)):
                        raise ValueError
                    value = int(float(value))
                elif param.type == "number":
                    value = float(value)
                elif param.type == "boolean":
                    if not isinstance(value, bool):
                        value = {"true": True, "yes": True, "false": False, "no": False}[str(value).lower()]
                else:
                    if isinstance(value, (dict, list)):
                        raise ValueError
                    value = str(value)
                    if "\0" in value or len(value) > 20_000:
                        raise ValueError
            except (ValueError, KeyError, OverflowError, TypeError):
                raise ToolError(f"'{name}' has to be a {param.type}") from None
            result[name] = value
        return result

    def describe(self) -> Dict[str, Any]:
        return {
            "name": self.name,
            "description": self.description,
            "parameters": {
                name: f"{p.type}{'' if p.required else ', optional'}: {p.description}" for name, p in self.params.items()
            },
        }


class ToolRegistry:
    def __init__(self) -> None:
        self._tools: Dict[str, Tool] = {}

    def add(self, *tools: Tool) -> None:
        for tool in tools:
            if tool.name in self._tools:
                raise ValueError(f"There are two tools called {tool.name}")
            self._tools[tool.name] = tool

    def remove_source(self, source: str) -> None:
        self._tools = {name: t for name, t in self._tools.items() if t.source != source}

    def get(self, name: str) -> Optional[Tool]:
        return self._tools.get(name)

    def all(self) -> List[Tool]:
        return list(self._tools.values())


def call(tool: Tool, params: Dict[str, Any]) -> Dict[str, Any]:
    """Runs a tool. The result always has 'success' and 'message'."""
    try:
        result = tool.run(**params) if _takes_keywords(tool.run) else tool.run(params)
    except ToolError as e:
        return {"success": False, "message": str(e)}
    except Exception as e:  # a broken tool must not end the assistant
        return {"success": False, "message": f"{tool.name} failed: {type(e).__name__}: {e}"}
    if isinstance(result, dict):
        success = bool(result.get("success", True))
        message = result.get("message") or result.get("error") or result.get("output") or ("Done" if success else "Failed")
        return {**result, "success": success, "message": str(message)}
    return {"success": True, "message": str(result) if result is not None else "Done"}


def _takes_keywords(function: Callable[..., Any]) -> bool:
    """Handlers of version 2 plugins take one dictionary called params."""
    return list(inspect.signature(function).parameters) != ["params"]
