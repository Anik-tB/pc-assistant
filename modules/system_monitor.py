"""Processor, memory, disk, battery, temperature and processes."""

import os
import threading
import time
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

import psutil

from .tools import ToolError

GB = 1024 ** 3


class SystemMonitor:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._stats: Dict[str, Any] = {}
        self._time = 0.0
        psutil.cpu_percent()  # the first value is always 0, later calls measure since the last one

    def stats(self, max_age: float = 1.0) -> Dict[str, Any]:
        """Several windows share one measurement."""
        with self._lock:
            if not self._stats or time.monotonic() - self._time > max_age:
                first = not self._stats
                self._stats = self._measure(0.1 if first else None)
                self._time = time.monotonic()
            return dict(self._stats)

    @staticmethod
    def _measure(interval: Optional[float]) -> Dict[str, Any]:
        ram = psutil.virtual_memory()
        disk = psutil.disk_usage(str(Path.home().anchor or "/"))
        stats: Dict[str, Any] = {
            "cpu_percent": psutil.cpu_percent(interval=interval),
            "ram_percent": ram.percent,
            "ram_used_gb": round((ram.total - ram.available) / GB, 1),
            "ram_total_gb": round(ram.total / GB, 1),
            "disk_percent": disk.percent,
            "disk_free_gb": round(disk.free / GB, 1),
            "disk_total_gb": round(disk.total / GB, 1),
            "uptime_seconds": int(time.time() - psutil.boot_time()),
            "cpu_temp": None,
            "battery_percent": None,
            "battery_charging": None,
        }
        try:
            sensors = psutil.sensors_temperatures()
            for name in ("coretemp", "k10temp", "zenpower", "cpu_thermal", "acpitz"):
                if sensors.get(name):
                    stats["cpu_temp"] = round(max(s.current for s in sensors[name]))
                    break
        except (AttributeError, OSError):
            pass  # not on Windows and macOS
        try:
            battery = psutil.sensors_battery()
        except (AttributeError, OSError):
            battery = None
        if battery:
            stats["battery_percent"] = round(battery.percent)
            stats["battery_charging"] = bool(battery.power_plugged)
        return stats

    @staticmethod
    def processes(sort: str = "memory", limit: int = 25) -> List[Dict[str, Any]]:
        found = []
        for process in psutil.process_iter(["pid", "name", "memory_info", "cpu_percent", "username"]):
            info = process.info
            memory = info["memory_info"]
            found.append({
                "pid": info["pid"],
                "name": info["name"] or "?",
                "user": info["username"] or "",
                "memory_mb": round(memory.rss / 1024 ** 2, 1) if memory else 0,
                "cpu_percent": round((info["cpu_percent"] or 0) / (psutil.cpu_count() or 1), 1),
            })
        found.sort(key=lambda p: p["cpu_percent" if sort == "cpu" else "memory_mb"], reverse=True)
        return found[:max(1, min(limit, 500))]


class ProcessControl:
    """Ends processes, but not the ones the computer or the assistant needs."""

    PROTECTED = {
        "systemd", "init", "launchd", "kernel_task", "loginwindow", "windowserver", "system", "csrss.exe", "wininit.exe",
        "winlogon.exe", "services.exe", "lsass.exe", "smss.exe", "svchost.exe", "dwm.exe", "explorer.exe", "xorg",
        "xwayland", "gnome-shell", "kwin_wayland", "hyprland", "sway", "gdm", "sddm", "dbus-daemon", "dbus-broker",
    }

    def __init__(self, iterate: Callable[..., Any] = psutil.process_iter, get: Callable[[int], Any] = psutil.Process) -> None:
        self._iterate, self._get = iterate, get

    def _check(self, process: Any) -> None:
        own = {os.getpid(), *(p.pid for p in psutil.Process().parents())}
        name = process.name()
        if process.pid <= 1 or process.pid in own or name.lower() in self.PROTECTED:
            raise ToolError(f"{name} ({process.pid}) is needed by the system or by this assistant, so it stays")

    @staticmethod
    def _end(processes: List[Any]) -> List[Any]:
        """Asks politely, then insists. Returns the ones that are left."""
        denied = []
        for process in processes:
            try:
                process.terminate()
            except psutil.NoSuchProcess:
                pass
            except psutil.AccessDenied:
                denied.append(process)
        waiting = [p for p in processes if p not in denied]
        _, alive = psutil.wait_procs(waiting, timeout=4)
        for process in alive:
            try:
                process.kill()
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                pass
        _, alive = psutil.wait_procs(alive, timeout=2)
        return denied + alive

    def describe(self, pid: int) -> str:
        try:
            return f"{self._get(pid).name()} ({pid})"
        except psutil.Error:
            return str(pid)

    def end(self, pid: int) -> str:
        try:
            process = self._get(pid)
            self._check(process)
            name = process.name()
        except (psutil.NoSuchProcess, ValueError):
            raise ToolError(f"There is no process {pid}") from None
        if self._end([process]):
            raise ToolError(f"No permission to end {name} ({pid})")
        return f"Ended {name} ({pid})"

    def close(self, name: str) -> str:
        """The exact program name counts, so that 'code' does not end every program with 'code' in it."""
        wanted = {name.lower(), f"{name.lower()}.exe"}
        found = []
        for process in self._iterate(["name"]):
            if (process.info["name"] or "").lower() in wanted:
                self._check(process)
                found.append(process)
        if not found:
            raise ToolError(f"{name} is not running")
        left = self._end(found)
        if left:
            raise ToolError(f"{len(left)} of {len(found)} processes of {name} could not be ended")
        return f"Closed {name}"


class AlertWatcher:
    """Reports a problem once, and again only after it was gone."""

    def __init__(self, limits: Dict[str, Any], report: Callable[[str, str], None]) -> None:
        self._limits, self._report = limits, report
        self._active: set = set()

    def check(self, stats: Dict[str, Any]) -> None:
        if not self._limits.get("enabled", True):
            return
        self._one("cpu_temp", stats["cpu_temp"], 5, lambda v: f"The processor is {v} °C hot")
        self._one("ram_percent", stats["ram_percent"], 5, lambda v: f"Memory is {v:.0f}% full")
        self._one("disk_percent", stats["disk_percent"], 2, lambda v: f"The disk is {v:.0f}% full")
        battery, limit = stats["battery_percent"], self._limits.get("battery_percent")
        if battery is not None and limit is not None:
            if battery <= limit and not stats["battery_charging"]:
                self._raise("battery", f"The battery is at {battery}%")
            elif stats["battery_charging"] or battery > limit + 5:
                self._active.discard("battery")

    def _one(self, key: str, value: Optional[float], margin: float, text: Callable[[float], str]) -> None:
        limit = self._limits.get(key)
        if value is None or limit is None:
            return
        if value >= limit:
            self._raise(key, text(value))
        elif value < limit - margin:
            self._active.discard(key)

    def _raise(self, key: str, text: str) -> None:
        if key not in self._active:
            self._active.add(key)
            self._report(key, text)
