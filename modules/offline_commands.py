"""
Common commands are understood without an AI: at once, free and offline.

A sentence has to match completely, everything else goes to the AI. English, and Bangla in Latin letters.
"""

import re
from typing import Any, Dict, Optional, Tuple

Command = Tuple[str, Dict[str, Any]]

_UNITS = {"s": 1 / 60, "m": 1, "h": 60}
_TIME = r"(?P<number>\d{1,5}) ?(?P<unit>s|sec|seconds?|m|min|minutes?|h|hours?)"
_THE = r"(?:the |my )?"

PATTERNS = [
    (r"(?:show )?(?:system )?(?:status|info)|how is my (?:pc|computer|laptop)|pc r obostha", "system_info"),
    (r"(?:show |check )?" + _THE + r"(?:cpu|ram|memory|disk|battery|temperature)(?: usage| space| level| status)?", "system_info"),
    (r"(?:list|show|top) (?:running )?processes", "list_processes"),
    (r"lock(?: " + _THE + r"(?:screen|pc|computer|laptop))?|(?:pc|screen) lock koro", "lock"),
    (r"(?:go to )?sleep|suspend", "sleep"),
    (r"(?:cancel|abort|stop) (?:" + _THE + r")?(?:shutdown|restart)", "cancel_shutdown"),
    (r"(?P<power>shut ?down|power off|restart|reboot)(?: " + _THE + r"(?:pc|computer|laptop))?(?: (?:in|after) " + _TIME + ")?", "power"),
    (r"pc (?P<power>bondho|restart) koro", "power"),
    (r"(?:unmute|mute|toggle mute)", "toggle_mute"),
    (r"(?:set )?volume (?:to )?(?P<percent>\d{1,3}) ?%?", "set_volume"),
    (r"(?:volume up|louder|volume barao)", "volume_up"),
    (r"(?:volume down|quieter|volume komao)", "volume_down"),
    (r"(?:play|pause|play ?/ ?pause)(?: (?:the )?(?:music|media|song))?", "media_play_pause"),
    (r"next(?: (?:song|track))?|porer gaan", "media_next"),
    (r"(?:previous|last) (?:song|track)|ager gaan", "media_previous"),
    (r"(?:take a )?screenshot", "take_screenshot"),
    (r"(?:end|kill) (?:process |pid )?(?P<pid>\d{1,8})", "end_process"),
    (r"(?:open|go to|visit) (?P<url>(?:https?://)?[\w-]+(?:\.[\w-]+)*\.[a-z]{2,}(?:[/?#]\S*)?)", "open_url"),
    (r"(?:search|google)(?: the web)?(?: for)? (?P<query>.+)", "web_search"),
    (r"(?:run|start) (?:routine )?(?P<routine>[\w -]+?)(?: routine)", "run_routine"),
    (r"run routine (?P<routine>[\w -]+)", "run_routine"),
    (r"(?:open|launch|start) (?P<app_name>[\w][\w .+-]{0,60})|(?P<app_name2>[\w][\w .+-]{0,60}) kholo", "open_app"),
    (r"(?:close|quit) (?P<app_name>[\w][\w .+-]{0,60})|(?P<app_name2>[\w][\w .+-]{0,60}) bondho koro", "close_app"),
    (r"find (?:all )?(?:files )?\*?\.?(?P<extension>[a-z0-9]{1,8}) files?(?: in (?P<path>.+))?", "find_files"),
    (r"find (?P<name>\S+)(?: in (?P<path>.+))?", "find_files"),
    (r"(?:largest|biggest) (?:files|folders)(?: in (?P<path>.+))?", "largest_folders"),
    (r"create folder (?P<path>.+)", "create_folder"),
    (r"(?:delete|trash) (?P<path>[~/.\w].*)", "delete_file"),
    (r"(?:tidy|clean up|organi[sz]e) (?P<path>.+)", "tidy_folder"),
    (r"remind me in " + _TIME + r"(?: to)? (?P<text>.+)", "remind"),
    (r"notify (?P<text>.+)", "notify"),
]
COMPILED = [(re.compile(pattern, re.IGNORECASE), tool) for pattern, tool in PATTERNS]


def _minutes(found: Dict[str, str]) -> Optional[float]:
    return int(found["number"]) * _UNITS[found["unit"][0].lower()] if found.get("number") else None


def parse(text: str) -> Optional[Command]:
    text = re.sub(r"\s+", " ", text).strip().rstrip("?!").strip()
    text = re.sub(r"^(?:please|can you|could you) |[ ,]please$", "", text, flags=re.IGNORECASE)
    for pattern, tool in COMPILED:
        match = pattern.fullmatch(text)
        if not match:
            continue
        found = {k: v.strip() for k, v in match.groupdict().items() if v}
        if "app_name2" in found:
            found["app_name"] = found.pop("app_name2")
        if tool == "power":
            minutes = _minutes(found)
            name = "restart" if found["power"].lower() in ("restart", "reboot") else "shutdown"
            return name, ({} if minutes is None else {"delay_minutes": max(1, round(minutes))})
        if tool == "remind":
            return tool, {"minutes": _minutes(found), "text": found["text"]}
        if tool in ("end_process", "set_volume"):
            return tool, {k: int(v) for k, v in found.items()}
        if tool == "run_routine":
            return tool, {"name": found["routine"]}
        return tool, dict(found)
    return None


HELP = """status · processes · open chrome · close chrome · open github.com · search <words>
find .pdf files in Downloads · find report · largest folders · create folder <path>
delete <path> (to the trash) · tidy Downloads · volume 40 · mute · play · next · screenshot
remind me in 20 minutes to <text> · lock · sleep · shutdown in 30 minutes · cancel shutdown
run routine <name>"""
