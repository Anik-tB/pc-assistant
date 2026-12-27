"""
Speech for the command line. Recognition uses Google's web service, so what is said near the microphone while it
is on goes to Google.
"""

import threading
from typing import Any, Callable, Dict, Optional


class VoiceError(Exception):
    pass


def command_after(wake_word: str, heard: str) -> Optional[str]:
    """None: the wake word was not said. An empty text: only the wake word was said."""
    before, found, after = heard.lower().partition(wake_word.lower())
    return heard[len(before) + len(found):].strip(" ,.!?") if found else None


class VoiceController:
    def __init__(self, settings: Dict[str, Any]) -> None:
        try:
            import pyttsx3
            import speech_recognition
        except ImportError:
            raise VoiceError("Voice needs more packages: pip install -r requirements-voice.txt") from None
        self._sr = speech_recognition
        self._wake_word = settings["wake_word"]
        self._language = settings["language"]
        self._stop = threading.Event()
        self._recognizer = speech_recognition.Recognizer()
        try:
            self._microphone = speech_recognition.Microphone()
            with self._microphone as source:
                self._recognizer.adjust_for_ambient_noise(source, duration=1)
        except (OSError, AttributeError) as e:
            raise VoiceError(f"No microphone can be used: {e}") from None
        try:
            self._voice = pyttsx3.init()
            self._voice.setProperty("rate", 170)
        except Exception:  # no speech output is not a reason to stop
            self._voice = None

    def speak(self, text: str) -> None:
        if self._voice is not None:
            self._voice.say(text[:400])
            self._voice.runAndWait()

    def listen(self, timeout: float = 5) -> Optional[str]:
        try:
            with self._microphone as source:
                audio = self._recognizer.listen(source, timeout=timeout, phrase_time_limit=12)
            return self._recognizer.recognize_google(audio, language=self._language)
        except (self._sr.WaitTimeoutError, self._sr.UnknownValueError):
            return None
        except self._sr.RequestError as e:
            raise VoiceError(f"The speech service cannot be reached: {e}") from None

    def confirm(self, question: str) -> bool:
        self.speak(question + " Say yes or no.")
        answer = (self.listen(8) or "").lower().split()
        return bool(answer) and answer[0].strip(",.!") in ("yes", "yeah", "ok", "okay", "ha", "hae")

    def run(self, command: Callable[[str], None]) -> None:
        """Waits for the wake word until stop() is called."""
        while not self._stop.is_set():
            heard = self.listen(3)
            said = command_after(self._wake_word, heard) if heard else None
            if said is None:
                continue
            if not said:
                self.speak("Yes?")
                said = self.listen(6)
            if said:
                command(said)

    def stop(self) -> None:
        self._stop.set()
