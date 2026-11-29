import os
from pathlib import Path
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")

PROVIDER = os.getenv("JARVIS_PROVIDER", "anthropic")  # "anthropic" or "openai" (any OpenAI-compatible API)
LLM_BASE_URL = os.getenv("LLM_BASE_URL", "")
LLM_API_KEY = os.getenv("LLM_API_KEY", "")
FALLBACK_MODELS = [m.strip() for m in os.getenv("JARVIS_FALLBACK_MODELS", "").split(",") if m.strip()]
MODEL = os.getenv("JARVIS_MODEL", "claude-sonnet-5-5" if PROVIDER == "anthropic" else "gemini-2.5-flash")
PORT = int(os.getenv("JARVIS_PORT", "8765"))
USER_NAME = "Salup Ghimire"
AUTO_EDITS = os.getenv("JARVIS_AUTO_APPROVE_EDITS", "0") == "1"
WORKSPACE = Path(os.getenv("JARVIS_WORKSPACE", ROOT / "workspace")).expanduser()
if not WORKSPACE.is_absolute():
    WORKSPACE = ROOT / WORKSPACE
WORKSPACE = WORKSPACE.resolve()
DATA = ROOT / "data"
WORKSPACE.mkdir(parents=True, exist_ok=True)
DATA.mkdir(exist_ok=True)

WEB_SEARCH = os.getenv("JARVIS_WEB_SEARCH", "1") == "1"
AUTO_FETCH = os.getenv("JARVIS_AUTO_APPROVE_FETCH", "0") == "1"
MAX_STEPS = int(os.getenv("JARVIS_MAX_STEPS", "25"))
