"""Pictures of the screen: saved as a file, or described by the AI."""

import base64
import io
import os
import subprocess
from datetime import datetime
from pathlib import Path

from modules.plugin_manager import Param, PluginBase, Tool, ToolError


class VisionPlugin(PluginBase):
    name = "Screen"
    version = "2.0.0"
    description = "Takes screenshots and answers questions about the screen"

    def initialize(self) -> bool:
        try:
            import PIL.Image  # noqa: F401
        except ImportError:
            self.reason = "Pillow is not installed"
            return False
        return True

    def tools(self):
        return [
            Tool("take_screenshot", "Saves a picture of the screen", self.save, confirm=False),
            Tool("look_at_screen", "Looks at the screen and answers a question about it", self.look,
                 {"question": Param("what to find out")}, confirm=True,
                 summary=lambda a: f"Send a picture of your whole screen to the AI ({self.assistant.ai.provider})?"),
        ]

    def _grab(self):
        from PIL import Image
        system = self.assistant.system
        if system.system == "linux" and os.environ.get("WAYLAND_DISPLAY"):
            if not system.which("grim"):
                raise ToolError("grim is needed for screenshots on Wayland")
            done = subprocess.run(["grim", "-"], capture_output=True, timeout=15)
            if done.returncode:
                raise ToolError("The screenshot was not possible")
            return Image.open(io.BytesIO(done.stdout)).convert("RGB")
        import mss
        try:
            with mss.mss() as screen:
                shot = screen.grab(screen.monitors[0])
                return Image.frombytes("RGB", shot.size, shot.bgra, "raw", "BGRX")
        except mss.ScreenShotError:
            raise ToolError("The screenshot was not possible") from None

    def save(self) -> str:
        folder = Path.home() / "Pictures" / "Screenshots"
        folder.mkdir(parents=True, exist_ok=True)
        file = folder / f"screenshot-{datetime.now():%Y-%m-%d-%H%M%S}.png"
        self._grab().save(file)
        return f"Saved {file}"

    def look(self, question: str) -> str:
        if self.assistant.ai.missing:
            raise ToolError(self.assistant.ai.missing)
        image = self._grab()
        image.thumbnail((1600, 1600))
        buffer = io.BytesIO()
        image.save(buffer, format="JPEG", quality=80)
        return self.assistant.ai.look(question, base64.b64encode(buffer.getvalue()).decode())
