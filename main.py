#!/usr/bin/env python3
"""PC Assistant on the command line. "python main.py --web" starts the web page."""

import argparse
import sys
from typing import Any, Dict, List, Optional

from rich.console import Console
from rich.markup import escape
from rich.panel import Panel
from rich.prompt import Confirm, Prompt
from rich.table import Table

from modules.ai_client import AIError
from modules.command_processor import CommandProcessor
from modules.offline_commands import HELP
from utils.logger import setup_logger
from utils.settings import SettingsError, data_dir, load_settings

console = Console()


class CommandLine:
    def __init__(self, config: Dict[str, Any], yes: bool = False) -> None:
        self.processor = CommandProcessor(config, finished=self._task_finished)
        self.yes = yes
        self.voice: Any = None

    def _task_finished(self, task: Dict[str, Any], result: Dict[str, Any]) -> None:
        console.print(f"\n[dim]{escape(task['name'])}: {escape(result['message'])}[/dim]")

    def _agrees(self, question: str) -> bool:
        if self.yes:
            return True
        if self.voice:
            console.print(f"[yellow]{escape(question)}[/yellow]")
            return self.voice.confirm(question)
        if not sys.stdin.isatty():
            console.print(f"[yellow]{escape(question)}[/yellow] Not done: nobody can answer here. --yes agrees to everything.")
            return False
        return Confirm.ask(f"[yellow]{escape(question)}[/yellow]", default=False)

    def execute(self, text: str) -> bool:
        run = self.processor.run(text, "voice" if self.voice else "cli")
        answer: Optional[bool] = None
        while True:
            try:
                with console.status("Working..."):
                    question = run.send(answer)  # type: ignore[arg-type]
                answer = self._agrees(question)
            except StopIteration as end:
                result = end.value
                break
            except KeyboardInterrupt:
                console.print("\n[yellow]Stopped[/yellow]")
                return False
        mark = "[green]✓[/green]" if result["success"] else "[red]✗[/red]"
        console.print(f"{mark} {escape(result['message'])}")
        if self.voice:
            self.voice.speak(result["message"])
        return bool(result["success"])

    def status(self) -> None:
        stats = self.processor.monitor.stats()
        table = Table(title="This computer")
        table.add_column("")
        table.add_column("", justify="right")
        table.add_row("Processor", f"{stats['cpu_percent']:.0f}%" + (f", {stats['cpu_temp']} °C" if stats["cpu_temp"] is not None else ""))
        table.add_row("Memory", f"{stats['ram_used_gb']} of {stats['ram_total_gb']} GB")
        table.add_row("Disk", f"{stats['disk_free_gb']} GB free")
        if stats["battery_percent"] is not None:
            table.add_row("Battery", f"{stats['battery_percent']}%" + (" charging" if stats["battery_charging"] else ""))
        console.print(table)

    def interactive(self) -> None:
        self.processor.scheduler.start()
        self.status()
        missing = self.processor.ai.missing
        console.print(Panel(escape(HELP), title="Commands"))
        console.print(f"[dim]{missing}: only these commands work.[/dim]" if missing else "[dim]Everything else goes to the AI.[/dim]")
        while True:
            try:
                text = Prompt.ask("\n[bold cyan]You[/bold cyan]").strip()
            except (EOFError, KeyboardInterrupt):
                break
            if text.lower() in ("exit", "quit", "bye"):
                break
            if text:
                self.execute(text)

    def listen(self) -> None:
        from modules.voice_controller import VoiceController
        self.voice = VoiceController(self.processor.config["voice"])
        self.processor.scheduler.start()
        console.print(f"Say “{self.processor.config['voice']['wake_word']}” and what to do. Ctrl+C ends.")
        try:
            self.voice.run(self.execute)
        except KeyboardInterrupt:
            self.voice.stop()


def main(arguments: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="PC Assistant")
    parser.add_argument("command", nargs="*", help="one command; without it you can type several")
    parser.add_argument("--web", action="store_true", help="start the web page")
    parser.add_argument("--voice", action="store_true", help="listen to the microphone")
    parser.add_argument("--yes", action="store_true", help="agree to all questions of this one command")
    parser.add_argument("--config", help="another settings file")
    options = parser.parse_args(arguments)
    try:
        config = load_settings(options.config)
        if options.web:
            from backend.main import serve
            serve(config)
            return 0
        setup_logger(data_dir(config))
        line = CommandLine(config, yes=options.yes and bool(options.command))
        try:
            if options.command:
                return 0 if line.execute(" ".join(options.command)) else 1
            line.listen() if options.voice else line.interactive()
        finally:
            line.processor.close()
        return 0
    except (SettingsError, AIError) as e:
        console.print(f"[red]{escape(str(e))}[/red]")
    except Exception as e:
        if type(e).__name__ != "VoiceError":
            raise
        console.print(f"[red]{escape(str(e))}[/red]")
    return 1


if __name__ == "__main__":
    sys.exit(main())
