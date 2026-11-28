"""Long-term memory in SQLite. Every row can be listed, edited and deleted by the user."""
import sqlite3
import time
from . import config

DB = config.DATA / "memory.db"


def _conn():
    c = sqlite3.connect(DB)
    c.row_factory = sqlite3.Row
    c.execute("""create table if not exists memories(
        id integer primary key autoincrement, topic text, content text, created real)""")
    return c


def add(topic: str, content: str) -> int:
    with _conn() as c:
        return c.execute("insert into memories(topic,content,created) values(?,?,?)",
                         (topic.strip(), content.strip(), time.time())).lastrowid


def all_memories() -> list[dict]:
    with _conn() as c:
        return [dict(r) for r in c.execute("select * from memories order by id")]


def search(query: str) -> list[dict]:
    words = [w for w in query.lower().split() if len(w) > 2] or [query.lower()]
    return [m for m in all_memories()
            if any(w in (m["topic"] + " " + m["content"]).lower() for w in words)]


def update(mid: int, content: str) -> bool:
    with _conn() as c:
        return c.execute("update memories set content=? where id=?", (content, mid)).rowcount > 0


def delete(mid: int) -> bool:
    with _conn() as c:
        return c.execute("delete from memories where id=?", (mid,)).rowcount > 0
