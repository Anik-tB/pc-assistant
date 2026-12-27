"""Runs commands at a time, regularly, or once. Tasks survive a restart."""

import logging
import time
from datetime import datetime, timedelta
from typing import Any, Callable, Dict, List

from apscheduler.jobstores.base import JobLookupError
from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.cron import CronTrigger
from apscheduler.triggers.date import DateTrigger
from apscheduler.triggers.interval import IntervalTrigger

from .memory_store import MemoryStore
from .tools import ToolError

logger = logging.getLogger("pc_assistant")
KINDS = ("cron", "interval", "once")
SHORTEST = 60


class TaskScheduler:
    def __init__(self, store: MemoryStore, run: Callable[[str, bool], Dict[str, Any]],
                 finished: Callable[[Dict[str, Any], Dict[str, Any]], None] = lambda task, result: None) -> None:
        """run gets the command and whether the user has approved actions that normally ask."""
        self._store, self._run, self._finished = store, run, finished
        self._scheduler = BackgroundScheduler(job_defaults={"coalesce": True, "max_instances": 1, "misfire_grace_time": 3600})

    def start(self) -> None:
        for task in self._store.tasks():
            if task["enabled"]:
                try:
                    self._schedule(task)
                except (ToolError, ValueError):
                    logger.exception("Task %s cannot be planned", task["id"])
        self._scheduler.start()

    def stop(self) -> None:
        if self._scheduler.running:
            self._scheduler.shutdown(wait=False)

    @staticmethod
    def _trigger(kind: str, value: str) -> Any:
        try:
            if kind == "cron":
                return CronTrigger.from_crontab(value)
            if kind == "interval":
                seconds = int(value)
                if not SHORTEST <= seconds <= 366 * 86400:
                    raise ToolError(f"The interval has to be at least {SHORTEST} seconds")
                return IntervalTrigger(seconds=seconds)
            if kind == "once":
                return DateTrigger(run_date=datetime.fromtimestamp(float(value)).astimezone())
        except ToolError:
            raise
        except (ValueError, OverflowError, OSError) as e:
            raise ToolError(f"This time is not possible: {e}") from None
        raise ToolError(f"The kind has to be one of {', '.join(KINDS)}")

    def _schedule(self, task: Dict[str, Any]) -> None:
        self._scheduler.add_job(self._execute, self._trigger(task["kind"], task["value"]), args=[task["id"]],
                                id=str(task["id"]), replace_existing=True)

    def _unschedule(self, task_id: int) -> None:
        try:
            self._scheduler.remove_job(str(task_id))
        except JobLookupError:
            pass

    def _execute(self, task_id: int) -> None:
        task = self._store.task(task_id)
        if not task or not task["enabled"]:
            return
        try:
            result = self._run(task["command"], bool(task["approved"]))
        except Exception as e:
            logger.exception("Task %s failed", task_id)
            result = {"success": False, "message": f"{type(e).__name__}: {e}"}
        self._store.task_ran(task_id, bool(result.get("success")), str(result.get("message", "")))
        if task["kind"] == "once":
            self._store.enable_task(task_id, False)
        self._finished(task, result)

    # ----- for the user

    def add(self, name: str, command: str, kind: str, value: str, approved: bool = False) -> Dict[str, Any]:
        name, command, value = name.strip(), command.strip(), str(value).strip()
        if not name or not command:
            raise ToolError("A task needs a name and a command")
        if len(name) > 100 or len(command) > 2000:
            raise ToolError("The name or the command is too long")
        self._trigger(kind, value)
        if kind == "once" and float(value) <= time.time():
            raise ToolError("This time is in the past")
        task = self._store.task(self._store.add_task(name, command, kind, value, approved))
        assert task
        self._schedule(task)
        return task

    def remind(self, minutes: float, text: str) -> str:
        if not 0 < minutes <= 60 * 24 * 366:
            raise ToolError("Choose a time between a few seconds and a year")
        when = datetime.now() + timedelta(minutes=minutes)
        self.add(f"Reminder: {text[:60]}", f"notify {text}", "once", str(when.timestamp()))
        return f"I will remind you at {when:%H:%M}" + (f" on {when:%d %B}" if when.date() != datetime.now().date() else "")

    def enable(self, task_id: int, enabled: bool) -> None:
        task = self._store.task(task_id)
        if not task:
            raise ToolError("This task does not exist")
        if enabled and task["kind"] == "once" and float(task["value"]) <= time.time():
            raise ToolError("The time of this task is over")
        self._store.enable_task(task_id, enabled)
        if enabled:
            self._schedule(task)
        else:
            self._unschedule(task_id)

    def delete(self, task_id: int) -> None:
        self._unschedule(task_id)
        if not self._store.delete_task(task_id):
            raise ToolError("This task does not exist")

    def list(self) -> List[Dict[str, Any]]:
        tasks = self._store.tasks()
        for task in tasks:
            job = self._scheduler.get_job(str(task["id"])) if task["enabled"] else None
            next_run = getattr(job, "next_run_time", None)
            task["next_run"] = int(next_run.timestamp()) if next_run else None
        return tasks
