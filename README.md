# Michael — Finals Plan: Dec 1–11

Study calendar with checkboxes (GitHub Pages) + daily reminders (GitHub Actions).

- `schedule.json`: the plan. Edit it to change times, tasks, or exam times; the site and the reminders both read from it.
- `index.html`: the calendar site.
- `progress.json`: your checkmarks (written by the site once sync is on).
- `scripts/remind.py` + `.github/workflows/reminders.yml`: reminders at ~12:20 PM, ~7 PM and ~11:30 PM Austin time.

## Setup (~10 min)

1. **Create the repo.** On github.com → New repository → name it `StudyplanMichael` → **Public** (free Pages needs public) → Create. Then "uploading an existing file" → drag in everything from this folder, including the `.github` folder → Commit.
   - If drag-and-drop skips `.github`: Add file → Create new file → name it `.github/workflows/reminders.yml` → paste the contents.
2. **Turn on the site.** Settings → Pages → Source: *Deploy from a branch* → `main` / `(root)` → Save. About a minute later it's live at `https://workermichael.github.io/study-plan/`.
3. **Phone notifications (the closest thing to a text, free).** Install the **ntfy** app (iOS/Android) → Subscribe to a topic. Make up a long random name nobody would guess, like `michael-finals-x7k29q`.
   Repo → Settings → Secrets and variables → Actions → New repository secret: `NTFY_TOPIC` = that name.
4. **Email (backup).** Gmail → Google Account → Security → turn on 2-Step Verification → search "App passwords" → create one. Add secrets:
   `EMAIL_USER` = your Gmail · `EMAIL_APP_PASSWORD` = the 16-character app password · `EMAIL_TO` = where to send it (can be the same Gmail).
5. **Test it.** Actions tab → *Study reminders* → Run workflow → slot `morning` → Run. You should get a push + email within a minute.
6. **Sync checkmarks (recommended).** Lets the reminders skip things you've already finished and keeps phone and laptop in sync.
   GitHub → Settings → Developer settings → Fine-grained tokens → Generate → Only select repositories: `study-plan` → Repository permissions → Contents: **Read and write** → 30-day expiration.
   On the site, tap **Sync setup** → paste it → Save & test. Do this once on each device.
   The token stays in that browser only; it's limited to this one repo and expires on its own.

## Real SMS (optional)

Carrier email-to-text addresses (vtext, tmomail, txt.att.net) are shut down or unreliable now, so free texting from GitHub isn't possible. For real SMS, Twilio works with these secrets:
`TWILIO_SID`, `TWILIO_TOKEN`, `TWILIO_FROM` (your Twilio number), `SMS_TO` (+1XXXXXXXXXX).
It needs a paid account and toll-free number verification, which can take days, so it probably won't be approved before these exams.

## After the 11th
Actions → Study reminders → ⋯ → Disable workflow. (The script also stops sending on its own after 12/11.)
