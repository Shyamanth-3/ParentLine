"""Create and seed badi_mitra.db. Re-run any time to reset demo data."""
import os
import random
import re
import sqlite3
from datetime import date, timedelta
from pathlib import Path

DB = Path(__file__).with_name("badi_mitra.db")

SCHEMA = """
CREATE TABLE students (student_id TEXT PRIMARY KEY, name TEXT, class TEXT, parent_name TEXT,
                       parent_phone TEXT, parent_pin TEXT, welcomed_at TEXT);
CREATE TABLE homework (class TEXT, date TEXT, subject TEXT, description TEXT);
CREATE TABLE marks (student_id TEXT, test_name TEXT, subject TEXT, marks INTEGER, max_marks INTEGER, date TEXT);
CREATE TABLE fees (student_id TEXT PRIMARY KEY, amount_due INTEGER, due_date TEXT, status TEXT);
CREATE TABLE attendance (student_id TEXT, date TEXT, status TEXT, UNIQUE(student_id, date));
CREATE TABLE absence_log (id INTEGER PRIMARY KEY, student_id TEXT, date TEXT, reason TEXT,
                          expected_return TEXT, escalate INTEGER, created_at TEXT DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE parent_messages (id INTEGER PRIMARY KEY, student_id TEXT, message TEXT,
                              created_at TEXT DEFAULT CURRENT_TIMESTAMP, read INTEGER DEFAULT 0);
CREATE TABLE announcements (id INTEGER PRIMARY KEY, text TEXT, created_at TEXT DEFAULT CURRENT_TIMESTAMP);
"""

CLASS = "6A"  # this dashboard is one class teacher's desk

STUDENTS = [  # id, name, parent, phone, pin. Demo: 1001 Ravi, 1003 low Maths, 1004 absences, 1005 fees due
    ("1001", "Ravi Kumar", "Lakshmi", "9000000001", "1234"),
    ("1002", "Sravani", "Venkatesh", "9000000002", "2345"),
    ("1003", "Mahesh", "Padma", "9000000003", "3456"),
    ("1004", "Keerthi", "Srinivas", "9000000004", "4567"),
    ("1005", "Harsha Vardhan", "Saritha", "9000000005", "5678"),
    ("1006", "Divya", "Ramesh", "9000000006", "6789"),
    ("1007", "Naveen", "Anjali", "9000000007", "7890"),
    ("1008", "Pooja", "Suresh", "9000000008", "8901"),
    ("1009", "Sai Teja", "Nagamani", "9000000009", "2468"),
    ("1010", "Bhavana", "Raju", "9000000010", "1357"),
    ("1011", "Charan", "Swapna", "9000000011", "3690"),
    ("1012", "Akhila", "Mallesh", "9000000012", "4826"),
    ("1013", "Vamshi", "Renuka", "9000000013", "5173"),
    ("1014", "Sneha", "Yadagiri", "9000000014", "6284"),
    ("1015", "Nikhil", "Sujatha", "9000000015", "7395"),
    ("1016", "Harika", "Prakash", "9000000016", "8406"),
    ("1017", "Ajay", "Kavitha", "9000000017", "9517"),
    ("1018", "Manasa", "Anjaiah", "9000000018", "1628"),
    ("1019", "Rohith", "Jyothi", "9000000019", "2739"),
    ("1020", "Deepika", "Narsimha", "9000000020", "3840"),
    ("1021", "Karthik", "Shobha", "9000000021", "4951"),
    ("1022", "Spandana", "Krishna", "9000000022", "5062"),
    ("1023", "Vinay", "Sunitha", "9000000023", "6173"),
    ("1024", "Likhitha", "Balaraju", "9000000024", "7284"),
    ("1025", "Pavan", "Vijaya", "9000000025", "8395"),
]

SUBJECTS = ["Telugu", "English", "Maths", "Science", "Social"]


def demo_phones():
    """DEMO_PHONES from env or .env (kept out of git: these are real people's phones)."""
    raw = os.getenv("DEMO_PHONES")
    env = Path(__file__).with_name(".env")
    if raw is None and env.exists():
        m = re.search(r"(?m)^DEMO_PHONES=(.*)$", env.read_text(encoding="utf-8"))
        raw = m and m.group(1)
    return [re.sub(r"\D", "", p)[-10:] for p in (raw or "").split(",") if p.strip()]


def assign_phones(ids, phones):
    """Shuffle students (fixed seed, same every reseed) and deal them out evenly across the phones."""
    order = random.Random(7).sample(ids, len(ids))
    return {sid: phones[i % len(phones)] for i, sid in enumerate(order)}


def main():
    con = sqlite3.connect(DB)  # drop tables instead of deleting the file: works while the server runs
    con.executescript("".join(f"DROP TABLE IF EXISTS {t};" for t in
                              ("students", "homework", "marks", "fees", "attendance", "absence_log", "parent_messages", "announcements")))
    con.executescript(SCHEMA)
    today = date.today()
    tomorrow = today + timedelta(days=1)

    con.executemany("INSERT INTO students VALUES (?,?,?,?,?,?,CURRENT_TIMESTAMP)",  # seeded parents already know their PIN
                    [(sid, name, CLASS, parent, phone, pin) for sid, name, parent, phone, pin in STUDENTS])
    phones = demo_phones()
    if phones:
        con.executemany("UPDATE students SET parent_phone = ? WHERE student_id = ?",
                        [(ph, sid) for sid, ph in assign_phones([r[0] for r in STUDENTS], phones).items()])

    con.executemany("INSERT INTO homework VALUES (?,?,?,?)", [
        (CLASS, today.isoformat(), "Maths", "Do sums 1 to 10 on page 42"),
        (CLASS, today.isoformat(), "Telugu", "Read lesson 5 and answer 5 questions"),
        (CLASS, tomorrow.isoformat(), "Science", "Draw a plant and label its parts"),
        (CLASS, tomorrow.isoformat(), "English", "Write meanings of 10 new words from chapter 3"),
    ])

    # Two tests; Unit Test 2 is the latest. Mahesh (1003) is weak in Maths.
    rows = []
    for test, d in (("Unit Test 1", today - timedelta(days=40)), ("Unit Test 2", today - timedelta(days=6))):
        for i, (sid, *_) in enumerate(STUDENTS):
            for j, subj in enumerate(SUBJECTS):
                m = 12 + (i * 3 + j * 5) % 13  # deterministic 12..24 out of 25
                if sid == "1003" and subj == "Maths":
                    m = 7
                rows.append((sid, test, subj, m, 25, d.isoformat()))
    con.executemany("INSERT INTO marks VALUES (?,?,?,?,?,?)", rows)

    # Harsha (1005) has pending fees; everyone else is paid.
    con.executemany("INSERT INTO fees VALUES (?,?,?,?)", [
        (sid, 4500, (today + timedelta(days=5)).isoformat(), "pending") if sid == "1005"
        else (sid, 0, None, "paid") for sid, *_ in STUDENTS
    ])

    # Keerthi (1004) already absent twice this month.
    first = today.replace(day=1)
    absent = {max(first, today - timedelta(days=k)) for k in (3, 7)}
    con.executemany("INSERT INTO attendance VALUES ('1004', ?, 'absent')", [(d.isoformat(),) for d in absent])

    con.commit()
    con.close()
    print(f"Seeded {DB.name}: {len(STUDENTS)} students across {len(phones) or 'fake'} parent phones, "
          f"homework for {today} and {tomorrow}")


if __name__ == "__main__":
    main()
