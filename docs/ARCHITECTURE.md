# JARVIS architecture, roadmap and trade-offs

## 1. What the vision really needs

| Capability | Depends on |
|---|---|
| Natural voice + text | speech-to-text, text-to-speech, streaming UI, interruption handling |
| Reasoning, multi-step tasks | an LLM with tool calling, an agent loop, step limits |
| Coding agent | file tools, shell, sandboxing, test running, Git |
| Computer control | OS-level tools, a permission system |
| Vision | screenshot capture, a vision-capable model |
| Long-term memory | durable store, editing/deleting, relevance retrieval |
| Unlimited features | a plugin registry with a tiny contract |
| Command-center UI | an event stream from the agent to the browser |

Everything depends on three things: the agent loop, the tool registry and the permission gate. They are built first and everything else plugs into them.

## 2. Architecture

```
 Browser UI (ui/index.html)            Python process (jarvis/)
 ┌──────────────────────────┐   WS    ┌───────────────────────────────────┐
 │ mic -> SpeechRecognition │ <-----> │ server.py  FastAPI + WebSocket    │
 │ speech <- SpeechSynthesis│  JSON   │   origin/host guard, approvals    │
 │ screen capture (frame)   │ events  │ brain.py   agent loop             │
 │ activity, memory, stats  │         │   model -> tool calls -> results  │
 └──────────────────────────┘         │ tools.py   registry + plugin load │
                                      │ builtin.py files, shell, memory,  │
                                      │            apps, system status    │
                                      │ memory.py  SQLite long-term store │
                                      └──────────────┬────────────────────┘
                                         plugins/*.py (drop-in features)
```

Event flow: the UI sends `user`, `stop` or `approval` messages. The brain emits `status`, `assistant`, `tool_start`, `tool_result` and `approval` events. The UI is only a view, so a mobile or terminal front end can be added later without touching the brain.

## 3. Key decisions and trade-offs

- **Provider-agnostic brain (v3).** `Brain` talks to Claude; `OpenAIBrain` talks to any OpenAI-compatible API (Gemini free tier, Groq, OpenRouter, Ollama). Tools, memory and UI are shared. Cost: free models are weaker at long tool loops, and free tiers have rate limits.
- **Cloud LLM over a local model.** Far better tool use, coding and vision. Cost: needs internet, per-use billing, and your prompts leave the machine. A local model can be swapped in later behind `Brain`.
- **Browser-based voice (Web Speech API) over Whisper + a TTS engine.** Zero installs and fast. Cost: Chrome/Edge only, and Chrome sends speech audio to Google. Roadmap replaces it with local Whisper and Piper.
- **One local web UI over Electron or a native app.** Much less code, and the UI is fully replaceable. Cost: no global hotkey or always-on wake word until a small desktop wrapper exists.
- **Plugin = one Python file with `@tool`.** Easy for you to extend. Cost: plugins run with full Python power, so only install code you wrote or read.
- **SQLite memory with keyword search.** Simple, inspectable and deletable. Cost: weaker recall than embeddings; the latest 40 memories are placed in every prompt. Embedding search is a roadmap item.
- **Workspace sandbox plus approval gate.** File access is confined to one folder. File edits, shell commands (except a short read-only allow-list), app launching and memory deletion ask first. Cost: more clicks. `JARVIS_AUTO_APPROVE_EDITS=1` relaxes edits only. This is a guard against mistakes, not a hardened sandbox: an approved shell command can do anything you can.
- **Local-only server.** Binds to 127.0.0.1 and rejects foreign Origin/Host headers, so a website you visit cannot drive JARVIS.

## 4. Roadmap

1. **M1 - Foundation (this folder).** Chat, voice, agent loop, approvals, files, shell, memory, screen frames, plugins, UI.
2. **M2 - Coding agent (done in v2).** `project_map`, `search_files`, line-range reads, diff previews in approvals, `run_tests`, git status/diff/commit. Still to do: JS/TS test runners beyond `npm test`, branch/PR helpers, symbol-aware refactors.
3. **M3 - Better memory.** Embedding search, conversation summaries saved across sessions, temporary vs long-term kinds, memory edit from the UI.
4. **M4 - Voice upgrade.** Local Whisper STT, Piper/Coqui TTS, streaming replies so speech starts before the answer ends, wake word.
5. **M5 - Desktop control.** Screenshot-then-click loop (pyautogui) with per-step approval, window and clipboard tools.
6. **M6 - Features of your own.** Basic web search and page reading are in v2; next a research assistant that saves notes, plus productivity, file intelligence, finance, smart home. Each is a plugin.
7. **M7 - Hardening.** Run commands in Docker or a VM, per-tool permission profiles, audit log, tests in CI.

## 5. Performance limits and fixes

- **Latency.** Each turn is a network round trip and tool loops add more. Fix: stream tokens (M4), use a smaller model for simple turns.
- **Voice self-interruption.** Speakers can feed JARVIS's voice back into the mic. Use headphones until echo handling exists.
- **Context growth.** History is pruned to about 40 messages and screenshots live for one turn only. Fix: summaries (M3).
- **Cost.** Screenshots and long tool output cost tokens; tool output is capped at 8,000 characters.
- **Blocking tools.** Sync tools run in threads; a cancelled turn cannot kill a thread already running a command (60 s timeout bounds it).
- **Single user, single machine.** One brain per browser connection. Fine for personal use.

## 6. Web access and its risk

Search runs on Anthropic's servers (`web_search`), so no extra key is needed. `fetch_url` reads pages locally and refuses private or loopback addresses, including via redirects. Remaining risk is prompt injection: a hostile page could try to steer the model. Defences are the system rule that web content is data, and approval for every command, commit and (by default) page fetch. Fetching is the one outbound channel, which is why it asks by default.
