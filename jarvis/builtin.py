"""Built-in tools: files, shell, memory, computer control, system status."""
import difflib
import os
import platform
import subprocess
import webbrowser

import psutil

from . import config, memory
from .tools import tool

WS = config.WORKSPACE


def safe_path(path: str):
    p = (WS / path).resolve()
    if p != WS and WS not in p.parents:
        raise ValueError(f"'{path}' is outside the workspace ({WS})")
    return p


def _edit_gate(_args):
    return not config.AUTO_EDITS


def _diff(old, new, name):
    d = "".join(difflib.unified_diff(old.splitlines(True), new.splitlines(True), f"a/{name}", f"b/{name}", n=2))
    return d[:3000] or "(no changes)"


def _preview_write(a):
    p = safe_path(a["path"])
    if not p.exists():
        return f"New file {a['path']} ({len(a['content'].splitlines())} lines)"
    return _diff(p.read_text(encoding="utf-8", errors="replace"), a["content"], a["path"])


def _preview_edit(a):
    return _diff(a["old"], a["new"], a["path"])


@tool("list_dir", "List files and folders in the workspace.",
      {"path": {"type": "string", "description": "Relative folder, '.' for the root", "optional": True}})
def list_dir(path="."):
    p = safe_path(path)
    return "\n".join(sorted(f"{c.name}{'/' if c.is_dir() else ''}" for c in p.iterdir())) or "(empty)"


@tool("read_file", "Read a text file. Whole file if short; otherwise or with start/end, numbered lines "
      "('N| text'; never include the 'N| ' prefix when editing).",
      {"path": {"type": "string", "description": "Relative file path"},
       "start": {"type": "integer", "description": "First line (1-based)", "optional": True},
       "end": {"type": "integer", "description": "Last line", "optional": True}})
def read_file(path, start=None, end=None):
    lines = safe_path(path).read_text(encoding="utf-8", errors="replace").splitlines()
    if start is None and end is None:
        if len(lines) <= 400:
            return "\n".join(lines)
        end = 400
    s, e = max(1, int(start or 1)), min(len(lines), int(end or len(lines)))
    body = "\n".join(f"{i}| {lines[i - 1]}" for i in range(s, e + 1))
    return f"{body}\n[lines {s}-{e} of {len(lines)}]"


@tool("write_file", "Create or overwrite a text file in the workspace.",
      {"path": {"type": "string", "description": "Relative file path"},
       "content": {"type": "string", "description": "Full file content"}}, sensitive=_edit_gate,
      preview=_preview_write)
def write_file(path, content):
    p = safe_path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(content, encoding="utf-8")
    return f"Wrote {len(content)} characters to {path}"


@tool("edit_file", "Replace one exact piece of text in a workspace file. Fails if it isn't found exactly once.",
      {"path": {"type": "string", "description": "Relative file path"},
       "old": {"type": "string", "description": "Exact text to replace"},
       "new": {"type": "string", "description": "Replacement text"}}, sensitive=_edit_gate,
      preview=_preview_edit)
def edit_file(path, old, new):
    p = safe_path(path)
    text = p.read_text(encoding="utf-8")
    if text.count(old) != 1:
        raise ValueError(f"'old' text found {text.count(old)} times; it must match exactly once")
    p.write_text(text.replace(old, new), encoding="utf-8")
    return f"Edited {path}"


SAFE_COMMANDS = ("git status", "git diff", "git log", "git branch", "ls", "dir", "pwd",
                 "python --version", "node --version")


def _command_gate(args):
    c = args.get("command", "").strip()
    read_only = any(c == s or c.startswith(s + " ") for s in SAFE_COMMANDS)
    return not (read_only and not any(ch in c for ch in ";&|><`$\n"))


@tool("run_command", "Run a shell command in the workspace (tests, git, builds). 60 second limit.",
      {"command": {"type": "string", "description": "The command line"}}, sensitive=_command_gate)
def run_command(command):
    r = subprocess.run(command, shell=True, cwd=WS, capture_output=True, text=True, timeout=60)
    return f"exit code {r.returncode}\n{r.stdout}{r.stderr}"


@tool("remember", "Save something worth keeping long-term about Salup, his projects or decisions.",
      {"topic": {"type": "string", "description": "Short topic label"},
       "content": {"type": "string", "description": "The fact, stated plainly"}})
def remember(topic, content):
    return f"Saved memory #{memory.add(topic, content)}"


@tool("recall", "Search long-term memory.", {"query": {"type": "string", "description": "Keywords"}})
def recall(query):
    hits = memory.search(query)
    return "\n".join(f"[{m['id']}] {m['topic']}: {m['content']}" for m in hits) or "No matching memories."


@tool("forget", "Delete a memory by id.", {"id": {"type": "integer", "description": "Memory id"}}, sensitive=True)
def forget(id):
    return "Deleted." if memory.delete(int(id)) else "No memory with that id."


@tool("system_status", "CPU, memory, disk and battery of this computer.", {})
def system_status():
    b = psutil.sensors_battery() if hasattr(psutil, "sensors_battery") else None
    return (f"CPU {psutil.cpu_percent(interval=0.3)}%, RAM {psutil.virtual_memory().percent}%, "
            f"disk {psutil.disk_usage(os.path.abspath(os.sep)).percent}%, "
            f"battery {round(b.percent) if b else 'n/a'}%, OS {platform.system()}")


@tool("open_url", "Open a web page in the default browser.",
      {"url": {"type": "string", "description": "http(s) URL"}})
def open_url(url):
    if not url.startswith(("http://", "https://")):
        raise ValueError("Only http(s) URLs are allowed")
    webbrowser.open(url)
    return f"Opened {url}"


@tool("open_app", "Launch an application on this computer.",
      {"name": {"type": "string", "description": "App name or executable"}}, sensitive=True)
def open_app(name):
    sys = platform.system()
    if sys == "Windows":
        os.startfile(name)  # noqa
    elif sys == "Darwin":
        subprocess.Popen(["open", "-a", name])
    else:
        subprocess.Popen([name])
    return f"Launched {name}"
