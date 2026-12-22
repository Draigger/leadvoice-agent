import secrets
import threading
from collections import defaultdict
from pathlib import Path
from typing import Literal

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, Response
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from . import interview, store
from .llm import from_env

load_dotenv()
app = FastAPI(title="LeadVoice")
# This app has no login and holds personal answers, so it answers only to this computer.
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1", "testserver"])
STATIC = Path(__file__).parent.parent / "static"
_locks: dict[str, threading.Lock] = defaultdict(threading.Lock)


class Start(BaseModel):
    name: str = Field(min_length=1, max_length=80, pattern=r"\S")
    lang: Literal["en", "hi"] = "en"


class Said(BaseModel):
    text: str = Field(min_length=1, max_length=3000, pattern=r"\S")
    step: int
    stage: str


@app.get("/")
def home():
    return FileResponse(STATIC / "index.html")


@app.get("/api/status")
def status():
    llm = from_env()
    return {"mode": llm.provider if llm else "demo", "model": llm.model if llm else "",
            "questions": [{"id": q["id"], "label": q["label"]} for q in interview.QUESTIONS]}


@app.post("/api/calls")
def start(s: Start):
    call = interview.new_call(secrets.token_urlsafe(12), s.name.strip(), s.lang)
    store.save(call)
    return interview.view(call)


@app.post("/api/calls/{call_id}/turn")
def turn(call_id: str, said: Said):
    with _locks[call_id]:
        call = store.load(call_id)
        if call is None:
            raise HTTPException(404, "This call no longer exists. Start a new one.")
        # A repeated request must not be recorded as the answer to the next question.
        if (said.step, said.stage) == (call["step"], call["stage"]):
            interview.turn(from_env(), call, said.text.strip())
            store.save(call)
        return interview.view(call)


@app.post("/api/calls/{call_id}/hangup")
def hangup(call_id: str):
    with _locks[call_id]:
        call = store.load(call_id)
        if call and call["stage"] in {"consent", "questions"}:
            call["stage"] = "stopped"
            store.save(call)
    return {"ok": True}


@app.get("/api/leads")
def leads():
    return store.leads()


@app.get("/api/leads.csv")
def export():
    return Response(store.to_csv().encode("utf-8-sig"), media_type="text/csv",
                    headers={"Content-Disposition": 'attachment; filename="leads.csv"'})


@app.delete("/api/leads/{call_id}")
def delete(call_id: str):
    store.delete(call_id)
    return {"ok": True}
