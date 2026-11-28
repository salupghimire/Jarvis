"""Tool registry. Add a capability by decorating a function with @tool, in
builtin.py or as a new file in plugins/. Nothing else has to change."""
import importlib.util
from pathlib import Path

TOOLS: dict = {}


def tool(name, description, params, sensitive=False, preview=None):
    """params: {arg: {"type": "string", "description": "...", "optional": True}}
    sensitive: True, False, or a function(args) -> bool deciding if approval is needed."""
    def deco(fn):
        props = {k: {a: b for a, b in v.items() if a != "optional"} for k, v in params.items()}
        TOOLS[name] = {
            "fn": fn, "sensitive": sensitive, "preview": preview,
            "schema": {"name": name, "description": description,
                       "input_schema": {"type": "object", "properties": props,
                                        "required": [k for k, v in params.items() if not v.get("optional")]}},
        }
        return fn
    return deco


def needs_approval(name, args) -> bool:
    s = TOOLS[name]["sensitive"]
    return bool(s(args)) if callable(s) else bool(s)


def schemas() -> list:
    return [t["schema"] for t in TOOLS.values()]


def load_plugins(folder: Path):
    for f in sorted(Path(folder).glob("*.py")):
        if f.name.startswith("_"):
            continue
        spec = importlib.util.spec_from_file_location(f"jarvis_plugin_{f.stem}", f)
        mod = importlib.util.module_from_spec(spec)
        try:
            spec.loader.exec_module(mod)
        except Exception as e:  # a broken plugin must not take JARVIS down
            print(f"[plugin {f.name}] failed to load: {e}")
