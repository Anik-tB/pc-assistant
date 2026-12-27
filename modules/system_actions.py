"""Opens programs and controls the computer. No action goes through a shell."""

import configparser
import os
import platform
import re
import shutil
import subprocess
import webbrowser
from pathlib import Path
from typing import Callable, Dict, List, Optional
from urllib.parse import urlsplit

from .tools import ToolError

NAME = re.compile(r"[\w][\w .+-]{0,60}")

# spoken name -> program names to try
APPS: Dict[str, Dict[str, List[str]]] = {
    "linux": {
        "chrome": ["google-chrome-stable", "google-chrome", "chromium"], "edge": ["microsoft-edge-stable", "microsoft-edge"],
        "vscode": ["code", "codium"], "vs code": ["code", "codium"],
        "files": ["nautilus", "dolphin", "thunar", "nemo"],
        "terminal": ["xdg-terminal-exec", "gnome-terminal", "konsole", "alacritty", "kitty", "foot", "xterm"],
        "calculator": ["gnome-calculator", "kcalc", "qalculate-gtk"], "notepad": ["gnome-text-editor", "gedit", "kate"],
    },
    "windows": {
        "chrome": ["chrome"], "edge": ["msedge"], "vscode": ["code"], "vs code": ["code"], "files": ["explorer"],
        "terminal": ["wt", "powershell"], "calculator": ["calc"], "word": ["winword"], "powerpoint": ["powerpnt"],
    },
    "darwin": {
        "chrome": ["Google Chrome"], "edge": ["Microsoft Edge"], "vscode": ["Visual Studio Code"],
        "vs code": ["Visual Studio Code"], "files": ["Finder"], "notepad": ["TextEdit"], "word": ["Microsoft Word"],
    },
}
# program that is opened -> name of its process, where they differ
PROCESS_NAMES = {"google-chrome-stable": "chrome", "google-chrome": "chrome", "microsoft-edge-stable": "msedge",
                 "microsoft-edge": "msedge"}


def run(args: List[str], timeout: float = 15) -> str:
    """Runs a program and returns its output."""
    try:
        done = subprocess.run(args, capture_output=True, text=True, timeout=timeout, errors="replace", stdin=subprocess.DEVNULL)
    except FileNotFoundError:
        raise ToolError(f"{args[0]} is not installed") from None
    except subprocess.TimeoutExpired:
        raise ToolError(f"{args[0]} did not answer in {timeout:.0f} seconds") from None
    if done.returncode != 0:
        raise ToolError((done.stderr or done.stdout).strip()[:300] or f"{args[0]} failed")
    return done.stdout.strip()


def launch(args: List[str]) -> None:
    """Starts a program that keeps running after the assistant ends."""
    options = {"start_new_session": True} if os.name != "nt" else {"creationflags": 0x00000208}
    subprocess.Popen(args, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, **options)


class SystemActions:
    def __init__(self, system: Optional[str] = None, run: Callable[..., str] = run, launch: Callable[[List[str]], None] = launch,
                 which: Callable[[str], Optional[str]] = shutil.which) -> None:
        self.system = (system or platform.system()).lower()
        self.run, self.launch, self.which = run, launch, which

    # ----- programs

    def _candidates(self, name: str) -> List[str]:
        name = name.strip()
        if not NAME.fullmatch(name):
            raise ToolError(f"'{name[:60]}' is not a program name")
        return APPS.get(self.system, {}).get(name.lower(), [name, name.lower()])

    def open_app(self, app_name: str) -> str:
        candidates = self._candidates(app_name)
        if self.system == "darwin":
            self.run(["open", "-a", candidates[0]])
            return f"Opened {app_name}"
        for candidate in candidates:
            path = self.which(candidate)
            if path:
                self.launch([path])
                return f"Opened {app_name}"
        if self.system == "windows":
            # finds programs that are registered but not in PATH; the name has no special characters
            self.run(["cmd", "/c", "start", "", candidates[0]])
            return f"Opened {app_name}"
        entry = self._desktop_entry(app_name)
        if entry and self.which("gtk-launch"):
            self.launch(["gtk-launch", entry])
            return f"Opened {app_name}"
        raise ToolError(f"There is no program called {app_name}")

    @staticmethod
    def _desktop_entry(name: str) -> Optional[str]:
        """Looks in the application menu of Linux."""
        base = [os.environ.get("XDG_DATA_HOME") or str(Path.home() / ".local/share")]
        base += (os.environ.get("XDG_DATA_DIRS") or "/usr/local/share:/usr/share").split(":")
        partly = None
        for folder in base:
            for file in sorted(Path(folder, "applications").glob("*.desktop")):
                parser = configparser.ConfigParser(interpolation=None, strict=False)
                try:
                    parser.read(file, encoding="utf-8")
                    entry = parser["Desktop Entry"]
                except (configparser.Error, KeyError, OSError, UnicodeDecodeError):
                    continue
                if entry.get("NoDisplay", "false") == "true" or entry.get("Hidden", "false") == "true":
                    continue
                title = entry.get("Name", "").lower()
                if title == name.lower():
                    return file.stem
                if partly is None and name.lower() in title.split():
                    partly = file.stem
        return partly

    def process_names(self, app_name: str) -> List[str]:
        names = []
        for candidate in self._candidates(app_name):
            name = PROCESS_NAMES.get(candidate, candidate)
            if name not in names:
                names.append(name)
        return names

    def open_path(self, path: str) -> str:
        if self.system == "windows":
            os.startfile(path)  # type: ignore[attr-defined]
        else:
            self.launch(["open" if self.system == "darwin" else "xdg-open", path])
        return f"Opened {path}"

    @staticmethod
    def web_address(url: str) -> str:
        url = url.strip()
        if "://" not in url:
            url = "https://" + url
        try:
            parts = urlsplit(url)
            valid = parts.scheme in ("http", "https") and parts.hostname and not re.search(r"[\s\x00-\x1f]", url)
        except ValueError:
            valid = False
        if not valid:
            raise ToolError("Only addresses with http or https can be opened")
        return url

    def open_url(self, url: str) -> str:
        url = self.web_address(url)
        if self.system == "linux":
            self.launch(["xdg-open", url])
        elif not webbrowser.open(url):
            raise ToolError("No browser was found")
        return f"Opened {url}"

    # ----- power

    def power(self, restart: bool, delay_minutes: int = 0) -> str:
        if not 0 <= delay_minutes <= 1440:
            raise ToolError("The delay has to be between 0 and 1440 minutes")
        if self.system == "windows":
            self.run(["shutdown", "/r" if restart else "/s", "/t", str(delay_minutes * 60)])
        elif self.system == "darwin":
            if delay_minutes:
                raise ToolError("macOS only allows this without a delay")
            self.run(["osascript", "-e", f'tell application "System Events" to {"restart" if restart else "shut down"}'])
        else:
            self.run(["shutdown", "-r" if restart else "-h", f"+{delay_minutes}" if delay_minutes else "now"])
        when = f"in {delay_minutes} minutes" if delay_minutes else "now"
        return f"The computer {'restarts' if restart else 'shuts down'} {when}"

    def cancel_power(self) -> str:
        if self.system == "darwin":
            raise ToolError("Nothing is planned")
        self.run(["shutdown", "/a" if self.system == "windows" else "-c"])
        return "The planned shutdown is cancelled"

    def sleep(self) -> str:
        self.run({"windows": ["rundll32.exe", "powrprof.dll,SetSuspendState", "0,1,0"],
                  "darwin": ["pmset", "sleepnow"]}.get(self.system, ["systemctl", "suspend"]))
        return "Going to sleep"

    def lock(self) -> str:
        self.run({"windows": ["rundll32.exe", "user32.dll,LockWorkStation"],
                  "darwin": ["pmset", "displaysleepnow"]}.get(self.system, ["loginctl", "lock-session"]))
        return "Locked the screen"

    def notify(self, text: str, title: str = "PC Assistant") -> str:
        """A desktop notification. The text is only data for the programs below."""
        text = text[:500]
        if self.system == "darwin":
            self.run(["osascript", "-e", "on run argv", "-e",
                      "display notification (item 1 of argv) with title (item 2 of argv)", "-e", "end run", text, title])
        elif self.system == "windows":
            script = ("Add-Type -AssemblyName System.Windows.Forms;Add-Type -AssemblyName System.Drawing;"
                      "$n=New-Object System.Windows.Forms.NotifyIcon;$n.Icon=[System.Drawing.SystemIcons]::Information;"
                      "$n.Visible=$true;$n.ShowBalloonTip(8000,$env:PCA_TITLE,$env:PCA_TEXT,'Info');Start-Sleep 9;$n.Dispose()")
            subprocess.Popen(["powershell", "-NoProfile", "-Command", script], creationflags=0x08000000,
                             env={**os.environ, "PCA_TITLE": title, "PCA_TEXT": text})
        else:
            self.run(["notify-send", "--app-name=PC Assistant", "--", title, text])
        return text
