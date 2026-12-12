#!/usr/bin/env bash
# Hit every tool once. Usage: ./test_tools.sh [base_url]   (reads TOOL_SECRET from env or .env)
set -e
BASE=${1:-http://localhost:8000}
SECRET=${TOOL_SECRET:-$(grep -s '^TOOL_SECRET=' .env | cut -d= -f2-)}

t() { echo "== $1"; curl -s -X POST "$BASE/tools/$1" -H "Content-Type: application/json" -H "X-Tool-Secret: $SECRET" -d "$2"; echo; }

t check_student         '{"student_id_or_phone":"1001"}'
t check_student         '{"student_id_or_phone":"1009"}'
t verify_parent         '{"student_id_or_phone":"1001","pin":"1234"}'
t verify_parent         '{"student_id_or_phone":"+91 90000 00005","pin":"5678"}'
t verify_parent         '{"student_id_or_phone":"1001","pin":"0000"}'
t get_homework          '{"class":"6A","date":"today"}'
t get_homework          '{"class":"7 B","date":"tomorrow"}'
t get_marks             '{"student_id":"1003"}'
t get_fee_status        '{"student_id":"1005"}'
t get_attendance        '{"student_id":"1004"}'
t leave_teacher_message '{"student_id":"1001","message":"Ravi repu school ki raadu"}'
t log_absence           '{"student_id":"1001","reason":"jwaram","expected_return":"Monday","escalate":false}'
t get_marks             '{"student_id":"9999"}'
