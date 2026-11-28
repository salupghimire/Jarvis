"""Coding-agent tools: project map, code search, git, tests."""
import ast
import fnmatch
import os
import re
import subprocess
from pathlib import Path

from . import config
from .builtin import WS, _edit_gate, safe_path
from .tools import tool

IGNORE = {".git", "node_modules", "__pycache__", ".venv", "venv", "dist", "build", ".idea", ".vscode"}
JS_SYMBOL = re.compile(r"^\s*(?:export\s+)?(?:default\s+)?(?:async\s+)?(?:function|class)\s+(\w+)")


def _files(root: Path):
    for d, dirs, files in os.walk(root):
        dirs[:] = sorted(x for x in dirs if x not in IGNORE)
        for f in sorted(files):
            yield Path(d) / f


def _symbols(p: Path):
    try:
        text = p.read_text(encoding="utf-8")
    except (UnicodeDecodeError, OSError):
        return []
    out = []
    if p.suffix == ".py":
        try:
            tree = ast.parse(text)
        except SyntaxError:
            return []
        for n in tree.body:
            if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)):
                out.append(f"    def {n.name} (L{n.lineno})")
            elif isinstance(n, ast.ClassDef):
                out.append(f"    class {n.name} (L{n.lineno})")
                out += [f"      def {m.name} (L{m.lineno})" for m in n.body
                        if isinstance(m, (ast.FunctionDef, ast.AsyncFunctionDef))]
    elif p.suffix in (".js", ".jsx", ".ts", ".tsx"):
        for i, line in enumerate(text.splitlines(), 1):
            m = JS_SYMBOL.match(line)
            if m:
                out.append(f"    {m.group(1)} (L{i})")
    return out


@tool("project_map", "Map of the project: every file, plus functions and classes in Python/JS/TS files. "
      "Start here to understand an unfamiliar codebase.",
      {"path": {"type": "string", "description": "Relative folder, default '.'", "optional": True}})
def project_map(path="."):
    root, lines = safe_path(path), []
    for f in _files(root):
        lines.append(str(f.relative_to(WS)))
        if f.stat().st_size < 200_000:
            lines += _symbols(f)
        if len(lines) > 400:
            lines.append("... truncated; map a subfolder for more")
            break
    return "\n".join(lines) or "(empty workspace)"


@tool("search_files", "Regex search across workspace text files. Returns file:line: text.",
      {"pattern": {"type": "string", "description": "Python regex"},
       "glob": {"type": "string", "description": "Filename filter such as *.py", "optional": True}})
def search_files(pattern, glob=None):
    rx, hits = re.compile(pattern), []
    for f in _files(WS):
        if glob and not fnmatch.fnmatch(f.name, glob):
            continue
        if f.stat().st_size > 500_000:
            continue
        try:
            for i, line in enumerate(f.read_text(encoding="utf-8").splitlines(), 1):
                if rx.search(line):
                    hits.append(f"{f.relative_to(WS)}:{i}: {line.strip()[:160]}")
        except (UnicodeDecodeError, OSError):
            continue
        if len(hits) >= 80:
            hits.append("... more matches; narrow the pattern")
            return "\n".join(hits)
    return "\n".join(hits) or "No matches."


def _git(*args):
    r = subprocess.run(["git", *args], cwd=WS, capture_output=True, text=True, timeout=30)
    return ((r.stdout + r.stderr).strip() or "(no output)")[:8000]


@tool("git_status", "Git branch and changed files.", {})
def git_status():
    return _git("status", "--short", "--branch")


@tool("git_diff", "Show uncommitted changes.",
      {"path": {"type": "string", "description": "Limit to one file", "optional": True},
       "staged": {"type": "boolean", "description": "Show staged changes instead", "optional": True}})
def git_diff(path=None, staged=False):
    args = ["diff"] + (["--staged"] if staged else []) + (["--", str(safe_path(path).relative_to(WS))] if path else [])
    return _git(*args)


@tool("git_commit", "Stage all changes and commit them.",
      {"message": {"type": "string", "description": "Commit message"}}, sensitive=True,
      preview=lambda a: _git("status", "--short") + "\n\nMessage: " + a["message"])
def git_commit(message):
    _git("add", "-A")
    return _git("commit", "-m", message)


@tool("run_tests", "Run the project's tests (pytest, or npm test if package.json exists) or a custom command. "
      "Returns the end of the output.",
      {"command": {"type": "string", "description": "Custom test command", "optional": True}},
      sensitive=lambda a: bool(a.get("command")) or not config.AUTO_EDITS)
def run_tests(command=None):
    command = command or ("npm test --silent" if (WS / "package.json").exists() else "python -m pytest -x -q")
    r = subprocess.run(command, shell=True, cwd=WS, capture_output=True, text=True, timeout=180)
    return f"$ {command}\nexit code {r.returncode}\n{(r.stdout + r.stderr)[-6000:]}"
