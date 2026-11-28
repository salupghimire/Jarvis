"""Example plugin. Drop any .py file in plugins/ that uses @tool and JARVIS picks it up on restart."""
from datetime import datetime
from jarvis.tools import tool


@tool("current_time", "Get the current local date and time.", {})
def current_time():
    return datetime.now().strftime("%A, %d %B %Y, %H:%M")
