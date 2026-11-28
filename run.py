import os
from jarvis.server import main

if __name__ == "__main__":
    from jarvis import config
    key = "ANTHROPIC_API_KEY" if config.PROVIDER == "anthropic" else "LLM_API_KEY"
    if not os.getenv(key):
        print(f"Set {key} in .env first (copy .env.example to .env).")
    main()
