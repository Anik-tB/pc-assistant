# PC Assistant

Control your computer by typing or speaking: open and close programs, find and tidy files, change the volume, plan a shutdown, set reminders. On the command line or in a page in the browser.

It works **without any AI**: common commands are understood at once and offline. With OpenAI, Gemini or Ollama it also understands your own words and combines several steps.

```text
You  open chrome
✓ Opened chrome
You  find pdf files in Downloads
✓ Found 12 files: ...
You  shutdown in 30 minutes
Shut the computer down in 30 minutes? [y/n]
```

## Start

Needs Python 3.10 or newer, for the web page also Node.js 20 or newer. Windows: double-click `start.bat`. Linux and macOS:

```bash
python -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt

python main.py                    # command line
python main.py "volume 40"        # one command
python main.py --voice            # after: pip install -r requirements-voice.txt

(cd frontend && npm ci && npm run build)   # once
python main.py --web              # shows the address of the page with its token
```

## What it can do

| | Examples |
|---|---|
| Programs | `open firefox`, `close vscode`, `kill 4711` |
| Files | `find *.mp3 files`, `largest folders`, `tidy Downloads`, `delete old.txt` (to the trash) |
| Computer | `status`, `lock`, `sleep`, `restart in 10 minutes`, `cancel shutdown` |
| Sound | `volume 40`, `mute`, `play`, `next` |
| Web | `open github.com`, `search best tea in Sylhet` |
| Time | `remind me in 20 minutes to drink water`, any command on a schedule |
| Routines | several commands under one name: `run routine work` |
| Screen (AI) | "what does this error on my screen mean" |
| Bangla | `chrome kholo`, `volume barao`, `pc bondho koro` |

The page also shows processor, memory, disk, battery and temperature live, warns when something is too hot or full, and has processes, file search, schedule, history and plugins.

## Settings

Everything has a default. To change something, copy `config.example.json` to `config.json`.

| Setting | |
|---|---|
| `ai.provider` | `none`, `openai`, `gemini` or `ollama` (runs on your computer) |
| `ai.api_key`, `ai.model`, `ai.base_url` | `base_url` allows every service with the OpenAI API |
| `files.allowed_dirs` | Folders the assistant may use; default is your home folder |
| `alerts` | From which value it warns |
| `web.host`, `web.port`, `web.token`, `web.allowed_hosts` | See below before you change `host` |
| `plugins.email`, `plugins.home_assistant` | Switches these plugins on |

Keys can also be environment variables, for example `PC_ASSISTANT_AI_KEY`, `PC_ASSISTANT_EMAIL_PASSWORD` or `PC_ASSISTANT_HOME_ASSISTANT_TOKEN`. All of them are in [utils/settings.py](utils/settings.py).

## Safety

- **You are asked before** anything that ends programs, deletes, moves many files, sends an e-mail, turns the computer off or shows your screen to the AI. The code decides this, not the AI.
- When the AI wants to open a page or read a file **you did not name**, you are asked too. A text in a file or e-mail could have given it the idea.
- Nothing goes through a shell, so a program name cannot contain a second command.
- Files: only the allowed folders, never keys and password files, and deleting means the trash.
- The page needs the token, listens only on this computer, and refuses requests from other web pages. With `web.host` `0.0.0.0` your network can reach it **without encryption**; use a VPN or an HTTPS proxy, and add its name to `web.allowed_hosts`.
- Schedules run alone, so a command that normally asks only runs when you ticked the box for it, and never through the AI.
- With an online AI, your words and the results of the tools go to that provider. With `--voice` and with "Speak" in Chrome, the sound goes to Google.

The history is in `data/assistant.db` and can be cleared on the page.

## Plugins

A file `plugins/something_plugin.py`:

```python
from modules.plugin_manager import Param, PluginBase, Tool

class Dice(PluginBase):
    name = "Dice"

    def tools(self):
        return [Tool("roll_dice", "Rolls a dice", self.roll, {"sides": Param("number of sides", "integer")})]

    def roll(self, sides):
        import random
        return f"It is {random.randint(1, sides)}"
```

`confirm=True` asks the user first. Plugins are normal programs with all your rights: only use ones you trust.

## Development

```bash
pip install -r requirements-dev.txt && pytest       # nothing on your computer is touched
python main.py --web & (cd frontend && npm run dev)  # page with live reload on port 3000
```

| Folder | |
|---|---|
| `modules/command_processor.py` | Tools, questions, routines, steps of the AI |
| `modules/offline_commands.py` | The commands that need no AI |
| `modules/system_actions.py`, `file_tools.py`, `system_monitor.py` | The computer |
| `backend/` | API, login, live values |
| `frontend/` | Page (React, MUI) |

## License

See [LICENSE](LICENSE).
