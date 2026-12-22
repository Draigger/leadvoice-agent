"""Saved calls in one small SQLite file, plus the spreadsheet export."""
import csv
import io
import json
import sqlite3
import time
from contextlib import closing
from pathlib import Path

from .interview import QUESTIONS

DB = Path(__file__).parent.parent / ".data" / "leads.db"


def _open():
    DB.parent.mkdir(exist_ok=True)
    db = sqlite3.connect(DB, timeout=10)
    db.execute("create table if not exists calls(id text primary key, at real not null, data text not null)")
    return closing(db)


def save(call: dict) -> None:
    with _open() as db, db:
        db.execute("insert into calls values(?,?,?) on conflict(id) do update set data=excluded.data",
                   (call["id"], time.time(), json.dumps(call, ensure_ascii=False)))


def load(call_id: str) -> dict | None:
    with _open() as db:
        row = db.execute("select data from calls where id=?", (call_id,)).fetchone()
    return json.loads(row[0]) if row else None


def delete(call_id: str) -> None:
    with _open() as db, db:
        db.execute("delete from calls where id=?", (call_id,))


def leads() -> list[dict]:
    with _open() as db:
        rows = db.execute("select at,data from calls order by at desc").fetchall()
    return [{"at": at, **json.loads(data)} for at, data in rows]


def _cell(value: str) -> str:
    """Stop spreadsheet apps from running a spoken "=..." as a formula."""
    return "'" + value if value[:1] in ("=", "+", "-", "@", "\t", "\r") else value


def to_csv() -> str:
    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow(["Date", "Name", "Status", "Language", *[q["label"] for q in QUESTIONS], "Team to follow up"])
    for c in leads():
        writer.writerow([time.strftime("%Y-%m-%d %H:%M", time.localtime(c["at"])), _cell(c["name"]), c["stage"], c["lang"],
                         *[_cell(c["answers"].get(q["id"], {}).get("note", "")) for q in QUESTIONS],
                         _cell(" | ".join(c["callbacks"]))])
    return out.getvalue()
