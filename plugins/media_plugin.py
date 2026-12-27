"""Volume and music."""

import ctypes

from modules.plugin_manager import Param, PluginBase, Tool, ToolError

# Key numbers of Windows
KEYS = {"mute": 0xAD, "down": 0xAE, "up": 0xAF, "next": 0xB0, "previous": 0xB1, "play-pause": 0xB3}


class MediaPlugin(PluginBase):
    name = "Media"
    version = "2.0.0"
    description = "Volume and playback on Linux, Windows and macOS"

    def tools(self):
        return [
            Tool("set_volume", "Sets the volume", self.set_volume, {"percent": Param("0 to 100", "integer")}),
            Tool("volume_up", "Makes it 10% louder", lambda: self.change("up")),
            Tool("volume_down", "Makes it 10% quieter", lambda: self.change("down")),
            Tool("toggle_mute", "Sound off or on", self.mute),
            Tool("media_play_pause", "Pauses or continues music and videos", lambda: self.play("play-pause")),
            Tool("media_next", "Next song", lambda: self.play("next")),
            Tool("media_previous", "Previous song", lambda: self.play("previous")),
        ]

    @property
    def _system(self):
        return self.assistant.system

    @staticmethod
    def _press(key: str, times: int = 1) -> None:
        for _ in range(times):
            ctypes.windll.user32.keybd_event(KEYS[key], 0, 0, 0)
            ctypes.windll.user32.keybd_event(KEYS[key], 0, 2, 0)

    def _linux(self, pipewire, pulse) -> None:
        if self._system.which("wpctl"):
            self._system.run(["wpctl", *pipewire])
        elif self._system.which("pactl"):
            self._system.run(["pactl", *pulse])
        else:
            raise ToolError("wpctl or pactl is needed to change the volume")

    def set_volume(self, percent: int) -> str:
        if not 0 <= percent <= 100:
            raise ToolError("The volume is between 0 and 100")
        if self._system.system == "windows":
            self._press("down", 50)  # every press changes 2%
            self._press("up", percent // 2)
        elif self._system.system == "darwin":
            self._system.run(["osascript", "-e", f"set volume output volume {percent}"])
        else:
            self._linux(["set-volume", "@DEFAULT_AUDIO_SINK@", f"{percent}%"], ["set-sink-volume", "@DEFAULT_SINK@", f"{percent}%"])
        return f"The volume is {percent}%"

    def change(self, direction: str) -> str:
        sign = "+" if direction == "up" else "-"
        if self._system.system == "windows":
            self._press(direction, 5)
        elif self._system.system == "darwin":
            self._system.run(["osascript", "-e", f"set volume output volume ((output volume of (get volume settings)) {sign} 10)"])
        else:
            self._linux(["set-volume", "-l", "1.0", "@DEFAULT_AUDIO_SINK@", f"10%{sign}"],
                        ["set-sink-volume", "@DEFAULT_SINK@", f"{sign}10%"])
        return "Louder" if direction == "up" else "Quieter"

    def mute(self) -> str:
        if self._system.system == "windows":
            self._press("mute")
        elif self._system.system == "darwin":
            self._system.run(["osascript", "-e", "set volume output muted not (output muted of (get volume settings))"])
        else:
            self._linux(["set-mute", "@DEFAULT_AUDIO_SINK@", "toggle"], ["set-sink-mute", "@DEFAULT_SINK@", "toggle"])
        return "Switched the sound off or on"

    def play(self, action: str) -> str:
        if self._system.system == "windows":
            self._press(action)
        elif self._system.system == "darwin":
            command = {"play-pause": "playpause", "next": "next track", "previous": "previous track"}[action]
            self._system.run(["osascript", "-e", f'tell application "Music" to {command}'])
        else:
            self._system.run(["playerctl", action])
        return {"play-pause": "Paused or continued", "next": "Next song", "previous": "Previous song"}[action]
