# JARVIS - Salup's personal AI

Local command center + agent. Read `docs/ARCHITECTURE.md` for design and roadmap.

## Setup

1. Install Python 3.10 or newer and Google Chrome or Microsoft Edge (needed for voice).
2. Get a free Gemini key (steps below) or use another provider.
3. In this folder:
   ```
   python -m venv .venv
   .venv\Scripts\activate        (Windows)     source .venv/bin/activate   (macOS/Linux)
   pip install -r requirements.txt
   copy .env.example .env        (Windows)     cp .env.example .env        (macOS/Linux)
   ```
4. Open `.env`, choose a provider block and paste your key (see the free key steps below). Optionally set `JARVIS_WORKSPACE` to a project folder you want JARVIS to work on.
5. Run `python run.py`, then open http://127.0.0.1:8765 in Chrome or Edge.

## Free API key (Google Gemini)

1. Open https://aistudio.google.com/apikey and sign in with a Google account.
2. Create an API key and copy it. The free tier does not require billing; it has per-minute and per-day limits that depend on the model (shown in AI Studio under rate limits).
3. In `.env` the Gemini block is already active: paste the key after `LLM_API_KEY=`.
4. If the model name stops working, pick a current one from AI Studio's model list and set `JARVIS_MODEL`.

Free-tier data may be used by Google to improve its products, so keep private material out of your prompts. Other free route: **Ollama** (block B in `.env.example`) runs a model on your own computer with no key and no data leaving it, but small local models are much weaker at multi-step coding. Paid Claude (block C) gives the best quality.

## Using it## Using it

- Type, or press **Voice on** and talk. Talking over JARVIS interrupts it. Use headphones.
- **Attach screen** captures one frame of a window or screen for your next message.
- Sensitive actions show an amber card. Nothing runs until you press **Allow**.
- The Memory panel lists everything JARVIS remembers; delete any entry there.
- Coding: JARVIS can map a project, search code, read line ranges, edit with a diff preview in the approval card, run tests, and use git (status, diff, commit). Point `JARVIS_WORKSPACE` at your project. `JARVIS_AUTO_APPROVE_EDITS=1` lets it edit and run default tests without asking; custom commands and commits still ask.
- Web: it searches the web on its own (Anthropic's search tool, or a free built-in search with other providers) and can read a page with `fetch_url`, which asks first by default. Web content is treated as untrusted, so a page cannot make it run commands.
- Try: "Create hello.py that prints the date, run it, and tell me the result."

## Add your own feature

Create `plugins/my_feature.py`, restart:
```python
from jarvis.tools import tool

@tool("word_count", "Count words in a workspace file.", {"path": {"type": "string", "description": "file"}})
def word_count(path):
    from jarvis.builtin import safe_path
    return len(safe_path(path).read_text().split())
```
Use `sensitive=True` on anything risky.

## Tests

`pytest` (covers memory, the workspace sandbox, approval rules, plugin loading).
