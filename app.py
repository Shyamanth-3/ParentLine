"""Badi Mitra backend: ElevenLabs server tools + outbound absence call.

Run:  python seed.py && uvicorn app:app --port 8000
"""
import json
import os
import re
import sqlite3
import sys
import urllib.error
import urllib.request
from datetime import date, timedelta
from pathlib import Path

from fastapi import APIRouter, Depends, FastAPI, Header, HTTPException, Request
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from seed import CLASS

sys.stdout.reconfigure(encoding="utf-8", errors="replace")  # Windows console + non-ASCII logs

ROOT = Path(__file__).parent
DB = ROOT / "badi_mitra.db"

# Minimal .env loader (KEY=VALUE lines); real env vars win.
if (ROOT / ".env").exists():
    for line in (ROOT / ".env").read_text().splitlines():
        if "=" in line and not line.lstrip().startswith("#"):
            k, v = line.split("=", 1)
            os.environ.setdefault(k.strip(), v.strip())

TOOL_SECRET = os.getenv("TOOL_SECRET", "")


def db():
    con = sqlite3.connect(DB)
    con.row_factory = sqlite3.Row
    return con


def digits(s: str) -> str:
    return re.sub(r"\D", "", s or "")


def student(con, student_id: str):
    row = con.execute("SELECT * FROM students WHERE student_id = ?", (digits(student_id),)).fetchone()
    if not row:
        raise HTTPException(404, "Student not found. Verify the parent first and use the student_id it returns.")
    return row


def check_secret(x_tool_secret: str = Header("")):
    if TOOL_SECRET and x_tool_secret != TOOL_SECRET:
        raise HTTPException(401, "bad tool secret")


def log(tool, body: BaseModel, result):
    print(f"[tool] {tool} {body.model_dump()} -> {json.dumps(result, ensure_ascii=False)}", flush=True)
    return result


tools = APIRouter(prefix="/tools", dependencies=[Depends(check_secret)])


class CheckIn(BaseModel):
    student_id_or_phone: str


@tools.post("/check_student")
def check_student(b: CheckIn):
    """Existence check only, so the agent can reject an unknown ID before asking for the PIN."""
    key = digits(b.student_id_or_phone)
    with db() as con:
        row = con.execute("SELECT 1 FROM students WHERE student_id = ? OR substr(parent_phone, -10) = substr(?, -10)",
                          (key, key)).fetchone() if key else None
    return log("check_student", b, {"found": bool(row)})


class VerifyIn(BaseModel):
    student_id_or_phone: str
    pin: str


@tools.post("/verify_parent")
def verify_parent(b: VerifyIn):
    key, pin = digits(b.student_id_or_phone), digits(b.pin)
    with db() as con:
        row = con.execute(
            "SELECT * FROM students WHERE (student_id = ? OR substr(parent_phone, -10) = substr(?, -10)) AND parent_pin = ?",
            (key, key, pin),
        ).fetchone() if key else None
    if not row:
        return log("verify_parent", b, {"verified": False})
    return log("verify_parent", b, {
        "verified": True, "student_id": row["student_id"], "student_name": row["name"],
        "parent_name": row["parent_name"], "class": row["class"], "announcements": announcements(),
    })


def announcements():
    """Latest school announcements, newest first. The agent reads them out right after verification."""
    with db() as con:
        return [r[0] for r in con.execute("SELECT text FROM announcements ORDER BY id DESC LIMIT 3")]


class HomeworkIn(BaseModel):
    class_: str = Field(alias="class")  # "class" is a Python keyword
    date: str = "today"


@tools.post("/get_homework")
def get_homework(b: HomeworkIn):
    d = b.date.strip().lower()
    day = {"today": date.today(), "tomorrow": date.today() + timedelta(days=1)}.get(d)
    day = day.isoformat() if day else d
    cls = re.sub(r"[\s-]", "", b.class_).upper()
    with db() as con:
        rows = con.execute("SELECT subject, description FROM homework WHERE class = ? AND date = ?", (cls, day)).fetchall()
    return log("get_homework", b, {"class": cls, "date": day, "homework": [dict(r) for r in rows]})


class StudentIn(BaseModel):
    student_id: str


@tools.post("/get_marks")
def get_marks(b: StudentIn):
    with db() as con:
        s = student(con, b.student_id)
        latest = con.execute("SELECT test_name, date FROM marks WHERE student_id = ? ORDER BY date DESC LIMIT 1",
                             (s["student_id"],)).fetchone()
        if not latest:
            return log("get_marks", b, {"test_name": None, "subjects": []})
        rows = con.execute("SELECT subject, marks, max_marks FROM marks WHERE student_id = ? AND test_name = ?",
                           (s["student_id"], latest["test_name"])).fetchall()
    return log("get_marks", b, {"test_name": latest["test_name"], "date": latest["date"], "subjects": [dict(r) for r in rows]})


@tools.post("/get_fee_status")
def get_fee_status(b: StudentIn):
    with db() as con:
        s = student(con, b.student_id)
        row = con.execute("SELECT amount_due, due_date, status FROM fees WHERE student_id = ?", (s["student_id"],)).fetchone()
    return log("get_fee_status", b, dict(row) if row else {"amount_due": 0, "due_date": None, "status": "paid"})


@tools.post("/get_attendance")
def get_attendance(b: StudentIn):
    month = date.today().strftime("%Y-%m")
    with db() as con:
        s = student(con, b.student_id)
        dates = [r[0] for r in con.execute(
            "SELECT date FROM attendance WHERE student_id = ? AND status = 'absent' AND date LIKE ? ORDER BY date",
            (s["student_id"], month + "%"))]
    return log("get_attendance", b, {"absent_days_this_month": len(dates), "dates": dates})


class MessageIn(BaseModel):
    student_id: str
    message: str


@tools.post("/leave_teacher_message")
def leave_teacher_message(b: MessageIn):
    with db() as con:
        s = student(con, b.student_id)
        con.execute("INSERT INTO parent_messages (student_id, message) VALUES (?, ?)", (s["student_id"], b.message))
    return log("leave_teacher_message", b, {"ok": True})


class AbsenceIn(BaseModel):
    student_id: str
    reason: str
    expected_return: str = ""
    escalate: bool = False


@tools.post("/log_absence")
def log_absence(b: AbsenceIn):
    today = date.today().isoformat()
    with db() as con:
        s = student(con, b.student_id)
        con.execute("INSERT INTO absence_log (student_id, date, reason, expected_return, escalate) VALUES (?,?,?,?,?)",
                    (s["student_id"], today, b.reason, b.expected_return, int(b.escalate)))
        con.execute("INSERT OR REPLACE INTO attendance VALUES (?, ?, 'absent')", (s["student_id"], today))
    return log("log_absence", b, {"ok": True})


app = FastAPI(title="Badi Mitra")
app.include_router(tools)


def local_only(request: Request):
    """Dashboard + call routes: this laptop only. Tunnel traffic carries cf-connecting-ip."""
    if "cf-connecting-ip" in request.headers or request.client.host not in ("127.0.0.1", "::1"):
        raise HTTPException(403, "dashboard is local-only")


local = APIRouter(dependencies=[Depends(local_only)])


def eleven(path, payload=None):
    """Call the ElevenLabs API with the server-side key; the browser never sees it."""
    key = os.getenv("ELEVENLABS_API_KEY")
    if not key:
        raise HTTPException(500, "Set ELEVENLABS_API_KEY in .env")
    req = urllib.request.Request(
        "https://api.elevenlabs.io" + path, data=json.dumps(payload).encode() if payload else None,
        headers={"xi-api-key": key, "Content-Type": "application/json"}, method="POST" if payload else "GET")
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            return json.loads(r.read())
    except urllib.error.HTTPError as e:
        raise HTTPException(502, f"ElevenLabs error {e.code}: {e.read().decode()[:500]}")


@app.get("/health")
def health():
    return {"ok": True}


@local.get("/")
def dashboard():
    return FileResponse(ROOT / "static" / "index.html")


@local.get("/parent")
def parent_phone():
    """Demo page: call the inbound helpline from the browser, as a parent would."""
    return FileResponse(ROOT / "static" / "parent.html")


@local.get("/api/state")
def state():
    """Everything the dashboard shows, in one poll. No PINs or phone numbers."""
    today = date.today().isoformat()
    with db() as con:
        students = [dict(r) for r in con.execute(
            "SELECT s.student_id, s.name, s.class, s.parent_name, s.welcomed_at IS NOT NULL AS welcomed, "
            "EXISTS(SELECT 1 FROM attendance a WHERE a.student_id = s.student_id AND a.date = ? AND a.status = 'absent') AS absent_today "
            "FROM students s ORDER BY s.class, s.student_id", (today,))]
        absences = [dict(r) for r in con.execute(
            "SELECT l.id, l.student_id, s.name, s.class, s.parent_name, l.reason, l.expected_return, l.escalate, l.created_at "
            "FROM absence_log l JOIN students s USING (student_id) ORDER BY l.id DESC LIMIT 50")]
        messages = [dict(r) for r in con.execute(
            "SELECT m.id, m.student_id, s.name, s.class, s.parent_name, m.message, m.created_at "
            "FROM parent_messages m JOIN students s USING (student_id) ORDER BY m.id DESC LIMIT 50")]
        notices = [dict(r) for r in con.execute("SELECT id, text, created_at FROM announcements ORDER BY id DESC")]
        next_id = str(max([int(x["student_id"]) for x in students] or [1000]) + 1)
    return {"today": today, "class": CLASS, "next_id": next_id,
            "students": students, "absences": absences, "messages": messages, "announcements": notices}


class Announcement(BaseModel):
    text: str


@local.post("/api/announcements")
def add_announcement(b: Announcement):
    text = " ".join(b.text.split())
    if not 0 < len(text) <= 300:
        raise HTTPException(422, "Write the announcement in 1 to 300 characters.")
    with db() as con:
        con.execute("INSERT INTO announcements (text) VALUES (?)", (text,))
    return {"ok": True}


@local.delete("/api/announcements/{ann_id}")
def remove_announcement(ann_id: int):
    with db() as con:
        con.execute("DELETE FROM announcements WHERE id = ?", (ann_id,))
    return {"ok": True}


class NewStudent(BaseModel):
    student_id: str
    pin: str
    name: str
    parent_name: str
    parent_phone: str


@local.post("/api/students")
def add_student(b: NewStudent):
    """Teacher registers a child and chooses their ID and PIN. The parent hears them on the welcome call."""
    sid, pin, phone = digits(b.student_id), digits(b.pin), digits(b.parent_phone)[-10:]
    name, parent = b.name.strip(), b.parent_name.strip()
    if not 3 <= len(sid) <= 6 or sid != b.student_id.strip():
        raise HTTPException(422, "Student ID must be 3 to 6 digits.")
    if len(pin) != 4 or pin != b.pin.strip():
        raise HTTPException(422, "PIN must be exactly 4 digits.")
    if len(phone) != 10:
        raise HTTPException(422, "Parent's phone must be a 10-digit mobile number.")
    if not (0 < len(name) <= 60 and 0 < len(parent) <= 60):
        raise HTTPException(422, "Enter the child's name and the parent's name.")
    with db() as con:
        if con.execute("SELECT 1 FROM students WHERE student_id = ?", (sid,)).fetchone():
            raise HTTPException(409, f"Student ID {sid} is already taken.")
        con.execute("INSERT INTO students VALUES (?,?,?,?,?,?,NULL)", (sid, name, CLASS, parent, phone, pin))
        con.execute("INSERT INTO fees VALUES (?, 0, NULL, 'paid')", (sid,))
    print(f"[teacher] added {sid} {name} ({CLASS})", flush=True)
    return {"ok": True, "student_id": sid}


def mark_welcomed(student_id):
    # ponytail: "welcomed" = welcome call started, not confirmed heard; add an agent webhook if that matters
    with db() as con:
        con.execute("UPDATE students SET welcomed_at = CURRENT_TIMESTAMP WHERE student_id = ?", (student_id,))


def welcome_vars(student_id):
    """Dynamic variables for the welcome call, including the PIN the teacher chose."""
    with db() as con:
        s = student(con, student_id)
    return s, {"student_id": s["student_id"], "student_name": s["name"], "parent_name": s["parent_name"],
               "class": s["class"], "pin": s["parent_pin"]}


@local.post("/api/welcome/{student_id}")
def welcome_browser(student_id: str):
    """Variables for a laptop welcome session (local-only, so the PIN stays on this machine)."""
    s, variables = welcome_vars(student_id)
    mark_welcomed(s["student_id"])
    return variables


@local.get("/api/token/{which}")
def token(which: str):
    """Short-lived signed URL so the browser can start an agent session over WebSocket.
    (WebSocket over 443 works on networks that block WebRTC's UDP media.)"""
    agent = {"inbound": os.getenv("INBOUND_AGENT_ID"), "absence": os.getenv("ABSENCE_AGENT_ID"),
             "welcome": os.getenv("WELCOME_AGENT_ID")}.get(which)
    if not agent:
        raise HTTPException(404, f"Set {which.upper()}_AGENT_ID in .env")
    return {"signed_url": eleven(f"/v1/convai/conversation/get-signed-url?agent_id={agent}")["signed_url"]}


def phone_call(agent_env, s, dynamic_variables):
    """Ring the parent via ElevenLabs + Twilio with the given agent."""
    agent, phone_id = os.getenv(agent_env), os.getenv("AGENT_PHONE_NUMBER_ID")
    if not (agent and phone_id):
        raise HTTPException(500, f"Set {agent_env} and AGENT_PHONE_NUMBER_ID in .env")
    # Twilio trial: the parent's number must be a Verified Caller ID (see DEMO_PHONES in .env).
    to = "+91" + s["parent_phone"]  # E.164
    result = eleven("/v1/convai/twilio/outbound-call", {
        "agent_id": agent, "agent_phone_number_id": phone_id, "to_number": to,
        "conversation_initiation_client_data": {"dynamic_variables": dynamic_variables},
    })
    print(f"[call] {agent_env} -> {to[:6]}... for {s['name']}: {result}", flush=True)
    if not result.get("success", True):  # ElevenLabs answers 200 even when Twilio refuses the call
        raise HTTPException(502, result.get("message") or "The call did not start.")
    return result


@local.post("/call/absence/{student_id}")
def call_absence(student_id: str):
    with db() as con:
        s = student(con, student_id)
    return phone_call("ABSENCE_AGENT_ID", s, {"student_id": s["student_id"], "student_name": s["name"],
                                              "parent_name": s["parent_name"], "class": s["class"]})


@local.post("/call/welcome/{student_id}")
def call_welcome(student_id: str):
    s, variables = welcome_vars(student_id)
    result = phone_call("WELCOME_AGENT_ID", s, variables)  # raises if the call didn't start
    mark_welcomed(s["student_id"])
    return result


app.include_router(local)
