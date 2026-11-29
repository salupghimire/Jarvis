"""Same agent, any OpenAI-compatible API: Google Gemini (free tier), Groq, OpenRouter, Ollama (local, free)."""
import asyncio
import json
import time

from . import config
from .brain import Brain
from .tools import schemas


class OpenAIBrain(Brain):
    def __init__(self, emit, approve):
        from openai import AsyncOpenAI
        self.emit, self.approve = emit, approve
        self.client = AsyncOpenAI(base_url=config.LLM_BASE_URL or None, api_key=config.LLM_API_KEY or "none",
                                  timeout=60, max_retries=0)  # we handle retries/switching ourselves
        self.history: list = []
        self.models = list(dict.fromkeys([config.MODEL, *config.FALLBACK_MODELS]))
        self.cool: dict = {}  # model -> time when it may be tried again
        self.current = self.models[0]

    def _prune(self):
        for m in self.history:  # screenshots are only kept for the turn they were sent in
            if m["role"] == "user" and isinstance(m["content"], list):
                m["content"] = [b for b in m["content"] if b["type"] != "image_url"]
        if len(self.history) > 60:
            h = self.history[-40:]
            while h and h[0]["role"] != "user":
                h.pop(0)
            self.history = h

    async def _create(self, **kw):
        """Try models in order. A model that is rate limited, times out or is not found is skipped
        for a while. If every model is unavailable, wait, then try them all again."""
        from openai import APITimeoutError, NotFoundError, RateLimitError
        last = None
        for rnd in range(3):
            for m in [x for x in self.models if self.cool.get(x, 0) <= time.time()]:
                try:
                    r = await self.client.chat.completions.create(model=m, **kw)
                except (RateLimitError, APITimeoutError, NotFoundError) as e:
                    last = e
                    reason = {"RateLimitError": "rate limit", "APITimeoutError": "timeout"}.get(type(e).__name__, "not found")
                    self.cool[m] = time.time() + (300 if reason != "rate limit" else 60)
                    if len(self.models) > 1:
                        await self.emit({"type": "tool_start", "name": f"{m} unavailable ({reason})", "input": {}})
                    continue
                if m != self.current:
                    await self.emit({"type": "tool_start", "name": "switched model", "input": {"to": m}})
                    self.current = m
                return r
            if rnd == 2:
                raise last
            wait = 25 * (rnd + 1)
            await self.emit({"type": "tool_start", "name": "waiting for rate limit", "input": {"seconds": wait}})
            await asyncio.sleep(wait)
            self.cool.clear()

    async def chat(self, text, image=None):
        self._prune()
        start = len(self.history)
        content = [{"type": "text", "text": text}]
        if image:
            content.append({"type": "image_url", "image_url": {"url": "data:image/jpeg;base64," + image}})
        self.history.append({"role": "user", "content": content})
        tools = [{"type": "function", "function": {"name": s["name"], "description": s["description"],
                                                   "parameters": s["input_schema"]}} for s in schemas()]
        try:
            for _ in range(config.MAX_STEPS):
                await self.emit({"type": "status", "state": "thinking"})
                r = await self._create(
                    tools=tools,
                    messages=[{"role": "system", "content": self.system()}] + self.history)
                m = r.choices[0].message
                msg = {"role": "assistant"}
                if m.content:
                    msg["content"] = m.content
                    await self.emit({"type": "assistant", "text": m.content})
                calls = m.tool_calls or []
                if calls:  # model_dump keeps provider extras such as Gemini thought signatures
                    msg["tool_calls"] = [c.model_dump(exclude_none=True) for c in calls]
                msg.setdefault("content", "")
                self.history.append(msg)
                if not calls:
                    if not m.content:  # never fail silently
                        why = r.choices[0].finish_reason
                        await self.emit({"type": "error", "text": f"The model sent an empty reply (finish reason: {why}). "
                                         "Try again, or set a different JARVIS_MODEL in .env."})
                    return
                for c in calls:
                    try:
                        args = json.loads(c.function.arguments or "{}")
                        await self.emit({"type": "tool_start", "name": c.function.name, "input": args})
                        ok, out = await self.run_tool(c.function.name, args)
                    except json.JSONDecodeError:
                        ok, out = False, "Tool arguments were not valid JSON."
                    await self.emit({"type": "tool_result", "name": c.function.name, "ok": ok, "output": out[:600]})
                    self.history.append({"role": "tool", "tool_call_id": c.id, "content": out})
            await self.emit({"type": "assistant", "text": f"I stopped after {config.MAX_STEPS} steps. Tell me to continue if you want more."})
        except asyncio.CancelledError:
            del self.history[start:]  # never leave a tool call without its result
            raise
