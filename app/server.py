"""FastAPI app: chat endpoint + static page. Open to everyone for now, so it is capped hard."""
import os
import threading
import time
import uuid
from collections import OrderedDict, defaultdict, deque

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel

from .agent.agent import make_client, run_turn
from .agent.tools import Toolbox
from .engine.data import data_end, list_coins
from .engine.runner import ResultStore

DATA_DIR = os.environ.get("DATA_DIR", "data")
RESULTS_DIR = os.environ.get("RESULTS_DIR", "results")
MAX_MESSAGE_CHARS = int(os.environ.get("MAX_MESSAGE_CHARS", "1000"))
DAILY_CAP = int(os.environ.get("DAILY_REQUEST_CAP", "300"))
PER_IP_PER_HOUR = int(os.environ.get("PER_IP_PER_HOUR", "20"))
MAX_SESSIONS = 200
MAX_TURNS_PER_SESSION = 20

app = FastAPI(title="EazyBot Strategy Helper (research)")
store = ResultStore(RESULTS_DIR)
_sessions = OrderedDict()
_lock = threading.Lock()
_ip_hits = defaultdict(deque)
_day = {"date": time.strftime("%Y-%m-%d"), "n": 0}
_client = None


def get_client():
    global _client
    if _client is None:
        _client = make_client()
    return _client


def _limits(ip):
    now = time.time()
    with _lock:
        today = time.strftime("%Y-%m-%d")
        if _day["date"] != today:
            _day.update(date=today, n=0)
        if _day["n"] >= DAILY_CAP:
            raise HTTPException(429, "The helper has reached its daily limit. Please try again tomorrow.")
        q = _ip_hits[ip]
        while q and now - q[0] > 3600:
            q.popleft()
        if len(q) >= PER_IP_PER_HOUR:
            raise HTTPException(429, "Too many questions this hour. Please wait a little.")
        q.append(now)
        _day["n"] += 1


def _session(sid):
    """History lives on the server only, so a visitor cannot inject fake tool results."""
    with _lock:
        if sid in _sessions:
            _sessions.move_to_end(sid)
            return sid, _sessions[sid]
        sid = uuid.uuid4().hex
        _sessions[sid] = {"history": [], "turns": 0, "lock": threading.Lock()}
        while len(_sessions) > MAX_SESSIONS:
            _sessions.popitem(last=False)
        return sid, _sessions[sid]


class ChatIn(BaseModel):
    message: str
    session_id: str | None = None


@app.get("/health")
def health():
    return {"ok": True, "coins": len(list_coins(DATA_DIR)), "data_ends": data_end(DATA_DIR)}


@app.post("/api/chat")
def chat(body: ChatIn, request: Request):
    text = body.message.strip()
    if not text:
        raise HTTPException(400, "Please type a question.")
    if len(text) > MAX_MESSAGE_CHARS:
        raise HTTPException(400, f"Please keep it under {MAX_MESSAGE_CHARS} characters.")
    ip = (request.headers.get("x-forwarded-for") or request.client.host or "?").split(",")[0].strip()
    _limits(ip)
    sid, s = _session(body.session_id)
    if s["turns"] >= MAX_TURNS_PER_SESSION:
        raise HTTPException(429, "This conversation is long. Please refresh the page to start a new one.")
    with s["lock"]:
        s["turns"] += 1
        try:
            reply, run_ids = run_turn(get_client(), Toolbox(DATA_DIR, store), s["history"], text)
        except HTTPException:
            raise
        except Exception:
            s["history"].clear()
            raise HTTPException(502, "The helper had a problem. Please try again.")
    return {"session_id": sid, "reply": reply, "run_ids": run_ids}


@app.get("/api/run/{run_id}")
def get_run(run_id: str):
    if not run_id.isalnum() or len(run_id) > 32:
        raise HTTPException(400, "Bad id")
    res = store.load(run_id)
    if not res:
        raise HTTPException(404, "Run not found")
    return res


@app.get("/api/data")
def data():
    return {"data_ends": data_end(DATA_DIR), "coins": list_coins(DATA_DIR)}


STATIC = os.path.join(os.path.dirname(__file__), "web")


@app.get("/")
def index():
    return FileResponse(os.path.join(STATIC, "index.html"))
