# Badi Mitra – Welcome Call (outbound)

Agent ID: `agent_5601m9n3e1g7ee1sby9829r7t3n8` (`WELCOME_AGENT_ID` in .env)

Triggered by the teacher's **Share ID & PIN** button on a newly added student (by phone: `POST /call/welcome/{id}`; or "On laptop": `POST /api/welcome/{id}` + WebRTC token).
Both routes are local-only, so the PIN never leaves the teacher's laptop except to ElevenLabs.

- Dynamic variables: student_id, student_name, parent_name, class, pin (test placeholders 1026 / Arjun / Sarojini / 6A / 4729)
- Same voice, LLM, languages and system tools as the other two agents. Has no webhook tools.
- Confirms it is speaking to {{parent_name}} first. If not, it gives no ID or PIN and ends the call.
- Reads the ID and PIN digit by digit, twice, repeats on request, and tells the parent to keep the PIN private.
- The student counts as "welcomed" once the call **starts**, not once the parent confirms hearing it. The button hides after that.
