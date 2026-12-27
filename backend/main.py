"""Web page and API. Start: python main.py --web"""

import asyncio
import contextlib
import logging
from pathlib import Path
from typing import Any, Dict, List, Optional

from fastapi import FastAPI, Request, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from modules.command_processor import CommandProcessor
from modules.system_monitor import AlertWatcher
from modules.tools import ToolError
from utils.logger import setup_logger
from utils.settings import data_dir, load_settings

from .security import COOKIE, Guard, load_token

logger = logging.getLogger("pc_assistant")
PAGE = Path(__file__).resolve().parent.parent / "frontend" / "dist"
OPEN = {"/api/health", "/api/login"}

CSP = ("default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; connect-src 'self' ws: wss:; "
       "frame-ancestors 'none'; base-uri 'none'; form-action 'self'")


class Login(BaseModel):
    token: str = Field(max_length=200)


class CommandInput(BaseModel):
    input: str = Field(min_length=1, max_length=4000)


class Answer(BaseModel):
    id: str = Field(max_length=100)
    agree: bool


class Routine(BaseModel):
    name: str = Field(max_length=60)
    steps: List[str] = Field(max_length=20)


class Task(BaseModel):
    name: str = Field(max_length=100)
    command: str = Field(max_length=2000)
    kind: str
    value: str = Field(max_length=100)
    approved: bool = False


class Enabled(BaseModel):
    enabled: bool


class Search(BaseModel):
    name: str = Field("", max_length=200)
    extension: str = Field("", max_length=20)
    path: str = Field("", max_length=1000)


class Events:
    """Sends news to all open pages, from any thread."""

    def __init__(self) -> None:
        self._queues: set = set()
        self._loop: Optional[asyncio.AbstractEventLoop] = None

    @contextlib.contextmanager
    def listen(self):
        self._loop = asyncio.get_running_loop()
        queue: asyncio.Queue = asyncio.Queue(maxsize=50)
        self._queues.add(queue)
        try:
            yield queue
        finally:
            self._queues.discard(queue)

    @property
    def watched(self) -> bool:
        return bool(self._queues)

    def send(self, kind: str, data: Any) -> None:
        if self._loop and not self._loop.is_closed():
            self._loop.call_soon_threadsafe(self._put, {"type": kind, "data": data})

    def _put(self, message: Dict[str, Any]) -> None:
        for queue in list(self._queues):
            if not queue.full():  # a page that does not read misses news instead of filling the memory
                queue.put_nowait(message)


def create_app(config: Optional[Dict[str, Any]] = None, processor: Optional[CommandProcessor] = None,
               page: Path = PAGE) -> FastAPI:
    config = config or load_settings()
    events = Events()

    def finished(task: Dict[str, Any], result: Dict[str, Any]) -> None:
        events.send("task", {"name": task["name"], "success": result["success"], "message": result["message"]})

    if processor is None:
        setup_logger(data_dir(config))
        processor = CommandProcessor(config, finished=finished)
    assistant = processor
    guard = Guard(load_token(config, data_dir(config)), config["web"]["allowed_hosts"])
    alerts: List[Dict[str, Any]] = []

    def alert(key: str, text: str) -> None:
        alerts.insert(0, {"key": key, "text": text})
        del alerts[20:]
        events.send("alert", alerts[0])
        try:
            assistant.system.notify(text)
        except ToolError as e:
            logger.info("No notification: %s", e)

    async def watch() -> None:
        watcher = AlertWatcher(config["alerts"], alert)
        count = 0
        while True:
            # quick while a page is open, rarely when nobody looks
            if events.watched or count % 15 == 0:
                try:
                    stats = await asyncio.to_thread(assistant.monitor.stats)
                    await asyncio.to_thread(watcher.check, stats)
                    events.send("stats", stats)
                except Exception:
                    logger.exception("Measuring failed")
            count += 1
            await asyncio.sleep(2)

    @contextlib.asynccontextmanager
    async def lifespan(_: FastAPI):
        assistant.scheduler.start()
        task = asyncio.create_task(watch())
        yield
        task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await task
        assistant.close()

    app = FastAPI(title="PC Assistant", version="3.0.0", lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
    app.state.guard = guard

    @app.middleware("http")
    async def protect(request: Request, call_next: Any) -> Response:
        host, path = request.headers.get("host"), request.url.path
        problem = None
        if not guard.host_ok(host):
            problem = JSONResponse({"detail": "This address is not allowed (web.allowed_hosts)"}, 400)
        elif request.method not in ("GET", "HEAD") and not guard.origin_ok(request.headers.get("origin"), host):
            problem = JSONResponse({"detail": "This request comes from another page"}, 403)
        elif path.startswith("/api/") and path not in OPEN and not guard.known(
                request.cookies.get(COOKIE), request.headers.get("authorization")):
            problem = JSONResponse({"detail": "Please sign in"}, 401)
        response = problem or await call_next(request)
        response.headers["Content-Security-Policy"] = CSP
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "no-referrer"
        if path.startswith("/api/"):
            response.headers["Cache-Control"] = "no-store"
        return response

    @app.exception_handler(ToolError)
    async def tool_error(_: Request, error: ToolError) -> JSONResponse:
        return JSONResponse({"detail": str(error)}, 400)

    @app.get("/api/health")
    def health() -> Dict[str, str]:
        return {"status": "ok"}

    @app.post("/api/login")
    def login(body: Login, request: Request) -> JSONResponse:
        right = guard.login(body.token.strip())
        if right is None:
            return JSONResponse({"detail": "Too many wrong tries. Wait five minutes"}, 429)
        if not right:
            return JSONResponse({"detail": "This token is wrong"}, 401)
        response = JSONResponse({"ok": True})
        response.set_cookie(COOKIE, guard.cookie, max_age=30 * 86400, httponly=True, samesite="strict",
                            secure=request.url.scheme == "https")
        return response

    @app.post("/api/logout")
    def logout() -> JSONResponse:
        response = JSONResponse({"ok": True})
        response.delete_cookie(COOKIE)
        return response

    @app.get("/api/overview")
    def overview() -> Dict[str, Any]:
        return {
            "stats": assistant.monitor.stats(), "alerts": alerts, "plugins": assistant.plugins.state,
            "ai": {"provider": assistant.ai.provider, "model": assistant.ai.model, "missing": assistant.ai.missing},
            "system": assistant.system.system,
        }

    @app.post("/api/command")
    def command(body: CommandInput) -> Dict[str, Any]:
        return assistant.begin(body.input, "web")

    @app.post("/api/command/answer")
    def answer(body: Answer) -> Dict[str, Any]:
        return assistant.resume(body.id, body.agree)

    @app.get("/api/processes")
    def processes(sort: str = "memory") -> List[Dict[str, Any]]:
        return assistant.monitor.processes(sort, 40)

    @app.post("/api/processes/{pid}/end")
    def end(pid: int) -> Dict[str, str]:
        message = assistant.processes.end(pid)
        assistant.store.add_history("web", f"end process {pid}", True, message, [])
        return {"message": message}

    @app.post("/api/files/search")
    def search(body: Search) -> Dict[str, Any]:
        return assistant.files.find(body.name, body.extension, body.path)

    @app.get("/api/history")
    def history(search: str = "", limit: int = 50) -> List[Dict[str, Any]]:
        return assistant.store.history(limit, search)

    @app.delete("/api/history")
    def clear_history() -> Dict[str, bool]:
        assistant.store.clear_history()
        return {"ok": True}

    @app.get("/api/routines")
    def routines() -> List[Dict[str, Any]]:
        return assistant.store.routines()

    @app.put("/api/routines")
    def save_routine(body: Routine) -> Dict[str, bool]:
        assistant.save_routine(body.name, body.steps)
        return {"ok": True}

    @app.delete("/api/routines/{name}")
    def delete_routine(name: str) -> Dict[str, bool]:
        return {"ok": assistant.store.delete_routine(name)}

    @app.get("/api/tasks")
    def tasks() -> List[Dict[str, Any]]:
        return assistant.scheduler.list()

    @app.post("/api/tasks")
    def add_task(body: Task) -> Dict[str, Any]:
        return assistant.scheduler.add(body.name, body.command, body.kind, body.value, body.approved)

    @app.patch("/api/tasks/{task_id}")
    def enable_task(task_id: int, body: Enabled) -> Dict[str, bool]:
        assistant.scheduler.enable(task_id, body.enabled)
        return {"ok": True}

    @app.delete("/api/tasks/{task_id}")
    def delete_task(task_id: int) -> Dict[str, bool]:
        assistant.scheduler.delete(task_id)
        return {"ok": True}

    @app.websocket("/ws")
    async def news(socket: WebSocket) -> None:
        host = socket.headers.get("host")
        if not (guard.host_ok(host) and guard.origin_ok(socket.headers.get("origin"), host)
                and guard.known(socket.cookies.get(COOKIE), socket.headers.get("authorization"))):
            await socket.close(4401)
            return
        await socket.accept()
        with events.listen() as queue:
            async def send() -> None:
                while True:
                    await socket.send_json(await queue.get())

            sender = asyncio.create_task(send())
            try:
                while True:
                    await socket.receive_text()
            except (WebSocketDisconnect, RuntimeError):
                pass
            finally:
                sender.cancel()
                with contextlib.suppress(asyncio.CancelledError, Exception):
                    await sender

    if (page / "index.html").exists():
        app.mount("/assets", StaticFiles(directory=page / "assets"), name="assets")

        @app.get("/")
        def index() -> FileResponse:
            return FileResponse(page / "index.html", headers={"Cache-Control": "no-cache"})
    else:
        @app.get("/")
        def not_built() -> Response:
            return Response("The page is not built yet: cd frontend && npm ci && npm run build", media_type="text/plain")

    return app


def serve(config: Dict[str, Any]) -> None:
    import uvicorn
    web = config["web"]
    app = create_app(config)
    host = "localhost" if web["host"] in ("127.0.0.1", "0.0.0.0", "::", "::1") else web["host"]
    print(f"\nPC Assistant: http://{host}:{web['port']}/#token={load_token(config, data_dir(config))}\n"
          "This address contains the key to your computer. Do not share it.\n")
    if web["host"] not in ("127.0.0.1", "localhost", "::1"):
        print("Other computers in your network can reach this page, and the connection is not encrypted.\n")
    uvicorn.run(app, host=web["host"], port=web["port"], log_level="warning", server_header=False)
