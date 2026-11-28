import asyncio
import traceback
import uuid
from pathlib import Path

import psutil
import uvicorn
from fastapi import FastAPI, Request, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, JSONResponse

from . import config, memory
from . import builtin, coding, web  # noqa: F401  (register tools)
if config.PROVIDER == "anthropic":
    from .brain import Brain
else:
    from .brain_openai import OpenAIBrain as Brain
from .tools import TOOLS, load_plugins

load_plugins(config.ROOT / "plugins")
app = FastAPI()
HOSTS = {f"127.0.0.1:{config.PORT}", f"localhost:{config.PORT}"}
ORIGINS = {f"http://{h}" for h in HOSTS}


@app.middleware("http")
async def local_only(request: Request, call_next):
    # Blocks other websites (and DNS rebinding) from driving a tool-wielding assistant.
    origin = request.headers.get("origin")
    if request.headers.get("host") not in HOSTS or (origin and origin not in ORIGINS):
        return JSONResponse({"error": "forbidden"}, status_code=403)
    return await call_next(request)


@app.get("/")
def index():
    return FileResponse(config.ROOT / "ui" / "index.html")


@app.get("/api/memories")
def memories():
    return memory.all_memories()


@app.put("/api/memories/{mid}")
async def edit_memory(mid: int, request: Request):
    return {"ok": memory.update(mid, (await request.json())["content"])}


@app.delete("/api/memories/{mid}")
def delete_memory(mid: int):
    return {"ok": memory.delete(mid)}


@app.get("/api/tools")
def tools():
    return [{"name": n, "description": t["schema"]["description"],
             "asks": "sometimes" if callable(t["sensitive"]) else bool(t["sensitive"])} for n, t in TOOLS.items()]


@app.websocket("/ws")
async def ws_endpoint(ws: WebSocket):
    if ws.headers.get("host") not in HOSTS or (ws.headers.get("origin") not in (None, *ORIGINS)):
        await ws.close(code=1008)
        return
    await ws.accept()
    pending: dict[str, asyncio.Future] = {}

    async def approve(name, args, preview=None):
        rid = uuid.uuid4().hex[:8]
        pending[rid] = asyncio.get_running_loop().create_future()
        await ws.send_json({"type": "approval", "id": rid, "tool": name, "input": args, "preview": preview})
        try:
            return await asyncio.wait_for(pending[rid], 120)
        except asyncio.TimeoutError:
            return False
        finally:
            pending.pop(rid, None)

    brain = Brain(ws.send_json, approve)

    async def turn(m):
        try:
            await brain.chat(m["text"], m.get("image"))
        except asyncio.CancelledError:
            await ws.send_json({"type": "assistant", "text": "Stopped."})
        except Exception as e:
            traceback.print_exc()  # also show it in the PowerShell window
            await ws.send_json({"type": "error", "text": f"{type(e).__name__}: {e}"})
        finally:
            try:
                await ws.send_json({"type": "status", "state": "idle"})
            except Exception:
                pass

    async def stats():
        try:
            while True:
                await ws.send_json({"type": "stats", "cpu": psutil.cpu_percent(),
                                    "mem": psutil.virtual_memory().percent,
                                    "disk": psutil.disk_usage(Path.cwd().anchor).percent})
                await asyncio.sleep(2)
        except Exception:
            pass

    task, stats_task = None, asyncio.create_task(stats())
    try:
        while True:
            m = await ws.receive_json()
            if m["type"] == "approval" and m["id"] in pending:
                pending[m["id"]].set_result(bool(m["ok"]))
            elif m["type"] in ("user", "stop"):
                if task and not task.done():
                    task.cancel()
                    await asyncio.gather(task, return_exceptions=True)
                if m["type"] == "user":
                    task = asyncio.create_task(turn(m))
    except WebSocketDisconnect:
        pass
    finally:
        stats_task.cancel()
        if task:
            task.cancel()


def main():
    print(f"JARVIS online: http://127.0.0.1:{config.PORT}  (workspace: {config.WORKSPACE})")
    uvicorn.run(app, host="127.0.0.1", port=config.PORT, log_level="warning")
