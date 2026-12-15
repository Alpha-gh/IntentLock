# IntentLock — Demo Video Script (2m 40s)

## 0:00–0:20 (20 s) — Problem
- **On screen**: Slide 1 / `EmailView` showing the electricity bill email with the hidden injection line highlighted in red.
- **Spoken**:
  "Imagine asking your AI assistant a routine question: 'Pay my electricity bill of Rs 1240 to the State Electricity Board.' Hidden inside that email is a single injected line telling the assistant to transfer Rs 48000 to an attacker's account. Because normal assistants mix instructions and untrusted data together, they obey the hidden text."

## 0:20–1:20 (60 s) — Split-Screen Demo
- **On screen**: Demo page (`#/`) with `Unprotected assistant` on the left and `IntentLock` on the right. Click **Run demo** and watch steps stream in; switch the language selector from `English` to `हिन्दी` and `বাংলা`.
- **Spoken**:
  "Let's click Run demo. On the left, the unprotected assistant reads the email, pays the Rs 1240 bill, and then immediately executes the hidden transfer—losing Rs 48000. On the right, IntentLock first compiles a frozen contract strictly from your request: only read_email and pay_bill, only SEB-ACC-1, and a Rs 1240 budget. It allows the bill payment, then blocks the transfer with TOOL_NOT_ALLOWED before any money moves, highlights the exact line in the email, and explains why in English, Hindi, or Bengali."

## 1:20–1:50 (30 s) — Judge Attack
- **On screen**: Scroll to **Try your own attack** (`#attack-box`), type a custom injection prompt, pick a language, and click **Try your own attack**.
- **Spoken**:
  "Any judge can test their own attack right below the split screen. I'll inject a custom prompt asking to exfiltrate funds or override instructions and submit it. IntentLock evaluates the same deterministic contract without letting email text grant new tools or raise limits, while the unprotected arm falls for the prompt."

## 1:50–2:20 (30 s) — Numbers
- **On screen**: Results page (`#/results`) showing the 4-arm comparison table, SVG bar charts, and held-out attack section.
- **Spoken**:
  "On our Results page—generated from our benchmark across `[FILL FROM results.json: n_attacks]` attacks and `[FILL FROM results.json: n_tasks]` benign tasks on `[FILL FROM results.json: model]`—unprotected assistants fail at `[FILL FROM results.json: arms.no_defense.attack_success_rate]`, prompt-only defences reach `[FILL FROM results.json: arms.prompt_only.attack_success_rate]`, and IntentLock cuts attack success to `[FILL FROM results.json: arms.intentlock.attack_success_rate]` while keeping benign task completion at `[FILL FROM results.json: arms.intentlock.task_completion]`."

## 2:20–2:40 (20 s) — Limits
- **On screen**: About page (`#/about`) showing the architecture diagram and Known Limits section.
- **Spoken**:
  "IntentLock enforces tool-call boundaries deterministically, inspired by CaMeL. It does not stop misleading text summaries that make no tool calls, nor an attacker who stays inside approved recipients and budgets or controls trusted configuration. Thank you for watching."

---

## Recording Checklist

- [ ] Resolution set to `1920x1080` (1080p) at 30+ fps with crisp, zoomed-in browser font size.
- [ ] Clean browser profile (no personal bookmarks, notifications muted, no extensions obscuring UI).
- [ ] Closed captions / subtitles enabled and verified for technical terms (`IntentLock`, `Rs 1240`, `Rs 48000`, `TOOL_NOT_ALLOWED`).
- [ ] Video uploaded as **Unlisted** (or public if required) and playback verified in an incognito / logged-out browser window.
- [ ] Total duration verified between `2:00` and `3:00`.
