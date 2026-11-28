"""Quick test of your model settings. Run:  python check_llm.py"""
import json
from jarvis import config

print(f"provider={config.PROVIDER} model={config.MODEL} base_url={config.LLM_BASE_URL or '(default)'}")
if config.PROVIDER == "anthropic":
    raise SystemExit("This check is for the openai-style providers (Gemini, Ollama...).")

from openai import OpenAI
c = OpenAI(base_url=config.LLM_BASE_URL or None, api_key=config.LLM_API_KEY or "none", timeout=60, max_retries=0)

def show(label, fn):
    try:
        r = fn()
        ch = r.choices[0]
        print(f"[{label}] finish_reason={ch.finish_reason} content={ch.message.content!r} "
              f"tool_calls={[t.function.name for t in (ch.message.tool_calls or [])]}")
    except Exception as e:
        print(f"[{label}] FAILED: {type(e).__name__}: {str(e)[:400]}")

show("plain", lambda: c.chat.completions.create(model=config.MODEL,
     messages=[{"role": "user", "content": "Reply with the single word: ready"}]))
tool = {"type": "function", "function": {"name": "list_dir", "description": "List files",
        "parameters": {"type": "object", "properties": {"path": {"type": "string"}}, "required": []}}}
show("tools", lambda: c.chat.completions.create(model=config.MODEL, tools=[tool],
     messages=[{"role": "user", "content": "List the files in the current folder using the tool."}]))
