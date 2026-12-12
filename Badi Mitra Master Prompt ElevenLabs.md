# MASTER PROMPT — "Badi Mitra" (బడి మిత్ర): Telugu Voice Helpline for Parents
## Built on ElevenLabs Agents

> Paste this whole file into your coding agent (Antigravity / Claude Code).
> Context: I'm building this live at a 3-hour voice-agent sprint. **It's already 4:20 PM. Demo is at ~6:45 PM.**
> **Before writing code, ask me any clarifying questions about choices that matter (API keys, tunnel tool, data format, which LLM inside ElevenLabs). Don't assume — ask first, then build phase by phase, and stop at the end of each phase so I can test.**

---

## 1. The problem (context + pitch)

Many parents in Telangana/AP can't read English, and some can't read at all. Schools still talk to them through English text: WhatsApp groups, SMS, ERP apps. So:
- Parents often **don't know their child skipped school** until much later.
- They miss **homework, test results and fee deadlines**.
- Teachers lose hours answering the same questions, often late at night, on their personal numbers.

**Badi Mitra** is a voice helpline that speaks simple Telugu. The parent just talks. No reading, typing or app.

---

## 2. Architecture (ElevenLabs does the voice, we do the data)

```
Parent (browser mic)  ⇄  ElevenLabs Agent (Telugu STT + LLM + Telugu TTS)
                                │  server tools (webhooks, HTTPS)
                                ▼
                     Public tunnel (ngrok / cloudflared)
                                ▼
                FastAPI backend + SQLite  ⇄  Teacher dashboard (web page)
```

- **ElevenLabs Agents** handles speech-to-text, the LLM, turn-taking and the Telugu voice. Configured in the ElevenLabs dashboard.
- **Two agents**:
  1. `Badi Mitra – Inbound` (parent calls the school)
  2. `Badi Mitra – Absence Call` (school calls the parent)
- **Server tools** (webhooks) let the agents read and write school data via our FastAPI backend.
- ElevenLabs runs in the cloud and **cannot reach localhost** → expose FastAPI with **ngrok or cloudflared**; tool URLs use that public HTTPS URL.
- **Teacher dashboard**: a page served by FastAPI that also starts the browser voice sessions.
- No phone numbers / telephony today: all calls run in the browser (laptop mic + earphones).

**Agent tasks before coding:** read the current ElevenLabs Agents docs (agents platform overview, server tools / webhooks, dynamic variables, the JS/React SDK or embed widget) because UI labels and SDK names change. Tell me what you'll use for: starting a web session from my page, passing per-call variables, and setting tool URLs.

---

## 3. Credit budget — IMPORTANT

I have **~131,000 ElevenLabs credits**: plenty for the sprint, so voice-test freely.
- Still test backend tools with **curl** first. It's faster than debugging by voice.
- Voice-test each flow as often as needed to tune the Telugu prompts, voice and turn-taking.
- Check the credit balance in the dashboard once around 5:30 PM to be safe.
- Freeze prompt changes at **6:30 PM** so the demo runs on a tested version.

---

## 4. Scope (keep it this small)

### Flow A — Inbound parent helpline
1. Greet in Telugu as the school's helpline.
2. **Verify parent**: student ID (or registered phone) + **4-digit PIN** spoken aloud → `verify_parent`. Max 2 attempts, then politely end.
3. Answer only via tools:
   - **Homework** today/tomorrow
   - **Latest test marks**
   - **Fee status**: amount due + due date
   - **Attendance**: days absent this month
   - **Leave a message for the class teacher** (e.g. "He'll be absent tomorrow")
4. End with a 1–2 sentence summary + goodbye.

### Flow B — Outbound absence call
1. On the dashboard, the teacher clicks **"Absent → Call parent"** for a student.
2. The page starts a browser session with the **Absence Call** agent, passing **dynamic variables**: `student_id`, `student_name`, `parent_name`, `class`.
3. Agent opens: *"Namaskaram {{parent_name}} garu, {{student_name}} ee roju school ki raaledu. Anni okay na?"*
4. Captures **reason** + **expected return date**, repeats them back, calls `log_absence`.
5. Serious reasons (illness, accident, death in family, child working, family problems) → `escalate=true`; agent says the class teacher will call. **No advice or counselling.**

### Teacher dashboard
- Student list with **"Absent → Call parent"** button (starts Flow B in the browser)
- A **"Parent helpline"** button that starts Flow A (to demo the inbound side)
- Live **absence log** (reason, return date, escalate flag highlighted)
- Live **parent messages** inbox
- Auto-refresh every 2–3 s so the room sees rows appear

### Out of scope today
Real phone numbers, login, multiple schools, payments → "next steps" in the pitch.

---

## 5. Data model (SQLite, seeded with realistic Telugu names)

1 school, 2 classes (6A, 7B), ~8 students.

- `students`: student_id, name, class, parent_name, parent_phone, parent_pin, preferred_language
- `homework`: class, date, subject, description_te, description_en
- `marks`: student_id, test_name, subject, marks, max_marks, date
- `fees`: student_id, amount_due, due_date, status
- `attendance`: student_id, date, status
- `absence_log`: id, student_id, date, reason, expected_return, escalate, created_at
- `parent_messages`: id, student_id, message, created_at, read

Seed so that one student has **pending fees**, one has **low marks in one subject**, one has **2 absences already this month**, and there's homework dated **today and tomorrow** (use the actual current date).

---

## 6. Server tools (FastAPI endpoints → registered as ElevenLabs webhook tools)

All return small JSON. Tool **descriptions** in ElevenLabs must clearly say when to call each one. Agents must **only speak facts returned by tools — never guess marks, dates or amounts.**

| Tool | Method / path | Input | Returns |
|---|---|---|---|
| `verify_parent` | POST `/tools/verify_parent` | student_id_or_phone, pin | verified, student_id, student_name, parent_name, class |
| `get_homework` | POST `/tools/get_homework` | class, date ("today"/"tomorrow"/YYYY-MM-DD) | list of {subject, description_te} |
| `get_marks` | POST `/tools/get_marks` | student_id | latest test, subject-wise marks |
| `get_fee_status` | POST `/tools/get_fee_status` | student_id | amount_due, due_date, status |
| `get_attendance` | POST `/tools/get_attendance` | student_id | absent_days_this_month, dates |
| `leave_teacher_message` | POST `/tools/leave_teacher_message` | student_id, message | ok |
| `log_absence` | POST `/tools/log_absence` | student_id, reason, expected_return, escalate | ok |

- Data tools reject calls without a verified `student_id` for the inbound agent (keep a simple in-memory "verified" check keyed by conversation, or just require the student_id returned by `verify_parent`, whichever is simpler; ask me).
- Optional: a shared secret header on tool calls so random internet traffic can't hit the tunnel.
- Log every tool call to the console (helps debugging without spending credits).

---

## 7. Agent configuration (write these for me as copy-paste text)

For **each** agent, produce: first message, system prompt, language setting, suggested voice criteria, tool list with descriptions and parameter schemas.

**Language & voice**
- Agent language: **Telugu**. Pick a voice that sounds natural in Telugu (check the voice library filter; tell me 2–3 options to try).
- Use the default low-latency model unless Telugu sounds poor, then tell me the alternative.

**System prompt rules (both agents)**
- **Simple spoken Telugu**, like Hyderabad parents actually talk. Common English words (fees, homework, test, school) are fine. No bookish Telugu.
- If the parent speaks English or Hindi, switch to it.
- **Short turns**: 1–2 sentences; one question at a time.
- Say numbers clearly and repeat amounts/dates once.
- Warm and respectful ("garu"). If unsure what was said, ask again; never guess.
- **Privacy**: nothing before PIN verification (inbound); never discuss other students.
- **Sensitive reasons**: one line of sympathy, log with escalate=true, say the teacher will contact them. No advice.
- Stay on school topics; politely decline anything else.
- Say a short filler while a tool runs ("ఒక్క నిమిషం, చూస్తున్నాను…").
- End with a short summary and goodbye.

**Inbound agent**: first message greets and asks for student ID or registered phone number.
**Absence agent**: uses dynamic variables `{{student_name}}`, `{{parent_name}}`, `{{student_id}}`, `{{class}}`; skips PIN; first message is the absence opener.

---

## 8. Build phases (stop after each for me to test)

**Phase 1 — Backend + data (4:25–5:00)**
FastAPI + SQLite, seed script, all tool endpoints, curl tests for each. Start the tunnel and confirm the public URL works.

**Phase 2 — Inbound agent (5:00–5:35)**
Generate the agent config text. I create the agent in the ElevenLabs dashboard and add tools with the tunnel URL. One short voice test: greet → PIN → homework.

**Phase 3 — Dashboard + absence agent (5:35–6:15)**
Dashboard page with live tables + buttons that start browser sessions (SDK or widget) with dynamic variables. Create the Absence Call agent. One short voice test of the absence flow.

**Phase 4 — Polish & freeze (6:15–6:35)**
Run both flows end to end a few times, fix prompts from the transcripts, tidy the dashboard UI, write the "if it breaks" checklist. Record a screen video of one good run as a backup. Freeze changes at 6:30.

**Phase 5 — Rehearse (6:35–6:45)**
Rehearse the demo script once out loud *without* starting the agent.

**Fallback rule:** if ElevenLabs Telugu quality isn't good enough by **5:40 PM**, tell me and switch the agent language to English/Hinglish (same tools) so the demo still works.

---

## 9. Demo script (~2.5 minutes)

1. **Hook (15 s):** "Many parents can't read the school's WhatsApp messages, so they find out their child skipped school weeks later. Badi Mitra lets them just talk, in Telugu."
2. **Inbound (60 s):** Click "Parent helpline" → give PIN → "Ee roju homework enti?" → "Fees enta undi?" → "Teacher ki cheppandi, repu raadu." → the message appears live on the dashboard.
3. **Absence call (60 s):** Teacher clicks "Absent → Call parent" for Ravi → agent: "Ravi ee roju school ki raaledu, anni okay na?" → parent: "Jwaram vachindi, Monday vastadu" → the absence log row appears with reason and return date.
4. **Close (15 s):** "No app, no reading, no typing. Next: real phone numbers, more Indian languages, and school ERP integration."

---

## 10. Deliverables

- FastAPI backend + seed script + README (run steps, env vars, tunnel command)
- `agents/inbound.md` and `agents/absence.md`: copy-paste agent config (first message, prompt, tools JSON)
- Teacher dashboard page with session buttons
- `.env.example` (ElevenLabs API key / agent IDs, tool secret)
- 5-line "if it breaks during the demo" checklist (restart backend → restart tunnel → update tool URLs in ElevenLabs → reload page → English fallback)

**Remember: ask me your clarifying questions first, especially ngrok vs cloudflared, whether I want the React SDK or the embed widget for starting sessions, and which LLM to pick inside ElevenLabs.**
