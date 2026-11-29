import sys, pathlib, pytest
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
from jarvis import memory, builtin
from jarvis.tools import TOOLS, needs_approval, load_plugins


def test_memory_crud(tmp_path, monkeypatch):
    monkeypatch.setattr(memory, "DB", tmp_path / "m.db")
    mid = memory.add("project", "building JARVIS")
    assert memory.search("jarvis")[0]["id"] == mid
    assert memory.update(mid, "updated") and memory.all_memories()[0]["content"] == "updated"
    assert memory.delete(mid) and memory.all_memories() == []


def test_workspace_sandbox():
    with pytest.raises(ValueError):
        builtin.safe_path("../../etc/passwd")
    with pytest.raises(ValueError):
        builtin.safe_path("/etc/passwd")


def test_approval_rules():
    assert not needs_approval("run_command", {"command": "git status"})
    assert needs_approval("run_command", {"command": "git status && rm -rf x"})
    assert needs_approval("run_command", {"command": "pip install x"})
    assert needs_approval("open_app", {"name": "x"}) and needs_approval("forget", {"id": 1})
    assert not needs_approval("read_file", {"path": "a"})


def test_plugin_autoload():
    load_plugins(pathlib.Path(__file__).resolve().parent.parent / "plugins")
    assert "current_time" in TOOLS


def _proj():
    from jarvis import config
    d = config.WORKSPACE / "t_proj"
    d.mkdir(exist_ok=True)
    (d / "a.py").write_text("class A:\n    def go(self):\n        return 1\n\ndef helper():\n    return 'needle'\n")
    (d / "b.js").write_text("export function render() {}\n")
    return d


def test_project_map_and_search():
    import shutil
    from jarvis import coding
    d = _proj()
    try:
        m = coding.project_map("t_proj")
        assert "class A (L1)" in m and "def go (L2)" in m and "render (L1)" in m
        assert "t_proj/a.py:6" in coding.search_files("needle", "*.py")
    finally:
        shutil.rmtree(d)


def test_read_range_and_diff_preview():
    import shutil
    d = _proj()
    try:
        out = builtin.read_file("t_proj/a.py", 2, 3)
        assert out.startswith("2|") and "[lines 2-3 of 6]" in out
        diff = builtin._preview_edit({"path": "a.py", "old": "return 1", "new": "return 2"})
        assert "-return 1" in diff and "+return 2" in diff
    finally:
        shutil.rmtree(d)


def test_fetch_blocks_private_addresses():
    from jarvis import web
    for u in ("http://127.0.0.1:8765/api/memories", "http://169.254.169.254/", "file:///etc/passwd"):
        with pytest.raises(ValueError):
            web.check_url(u)


def test_new_tools_and_gates():
    from jarvis import coding, web  # noqa: F401
    assert needs_approval("fetch_url", {"url": "https://x.org"}) and needs_approval("git_commit", {"message": "m"})
    assert not needs_approval("git_status", {}) and not needs_approval("project_map", {})


def test_openai_brain_tool_loop():
    import asyncio, json, sys, types
    sys.modules.setdefault("anthropic", types.ModuleType("anthropic"))
    fake_openai = types.ModuleType("openai")
    for n in ("RateLimitError", "APITimeoutError", "NotFoundError"):
        setattr(fake_openai, n, type(n, (Exception,), {}))
    sys.modules["openai"] = fake_openai
    from types import SimpleNamespace as NS
    from jarvis.brain_openai import OpenAIBrain

    def call(name, args):
        d = {"id": "c1", "type": "function", "function": {"name": name, "arguments": json.dumps(args)}}
        return NS(id="c1", function=NS(name=name, arguments=json.dumps(args)), model_dump=lambda **k: d)

    replies = [NS(content=None, tool_calls=[call("list_dir", {"path": "."})]),
               NS(content="Done.", tool_calls=None)]

    class Fake:
        class chat:
            class completions:
                @staticmethod
                async def create(**kw):
                    return NS(choices=[NS(message=replies.pop(0))])

    events = []

    async def emit(e): events.append(e["type"])
    async def approve(*a): return True

    b = OpenAIBrain.__new__(OpenAIBrain)
    b.emit, b.approve, b.client, b.history = emit, approve, Fake(), []
    b.models, b.cool, b.current = ["m1"], {}, "m1"
    asyncio.run(b.chat("what is in my workspace?"))
    assert [m["role"] for m in b.history] == ["user", "assistant", "tool", "assistant"]
    assert "tool_start" in events and "assistant" in events


def test_rate_limit_retry(monkeypatch=None):
    import asyncio, sys
    from types import SimpleNamespace as NS
    from jarvis.brain_openai import OpenAIBrain
    RateLimitError = sys.modules["openai"].RateLimitError
    state = {"n": 0}

    class Fake:
        class chat:
            class completions:
                @staticmethod
                async def create(**kw):
                    state["n"] += 1
                    if state["n"] == 1:
                        raise RateLimitError("429")
                    return NS(choices=[NS(message=NS(content="ok", tool_calls=None), finish_reason="stop")])

    events = []

    async def emit(e): events.append(e)

    async def run():
        real, asyncio.sleep = asyncio.sleep, (lambda s: real(0))
        try:
            b = OpenAIBrain.__new__(OpenAIBrain)
            b.emit, b.client, b.history = emit, Fake(), []
            b.models, b.cool, b.current = ["m1"], {}, "m1"
            await b.chat("hi")
        finally:
            asyncio.sleep = real

    asyncio.run(run())
    assert state["n"] == 2 and any(e.get("name") == "waiting for rate limit" for e in events)


def test_model_fallback_switches_on_rate_limit():
    import asyncio, sys
    from types import SimpleNamespace as NS
    from jarvis.brain_openai import OpenAIBrain
    RateLimitError = sys.modules["openai"].RateLimitError
    used = []

    class Fake:
        class chat:
            class completions:
                @staticmethod
                async def create(model, **kw):
                    used.append(model)
                    if model == "m1":
                        raise RateLimitError("429")
                    return NS(choices=[NS(message=NS(content="ok", tool_calls=None), finish_reason="stop")])

    events = []

    async def emit(e): events.append(e)

    b = OpenAIBrain.__new__(OpenAIBrain)
    b.emit, b.client, b.history = emit, Fake(), []
    b.models, b.cool, b.current = ["m1", "m2"], {}, "m1"
    asyncio.run(b.chat("hi"))
    assert used == ["m1", "m2"] and b.current == "m2"
    assert any(e.get("name") == "switched model" for e in events)
    asyncio.run(b.chat("again"))  # m1 is cooling down, so it is not retried first
    assert used[-1] == "m2" and used.count("m1") == 1
