"""Daily study reminders for the Finals Sprint plan.

Runs from GitHub Actions 3x a day. Reads schedule.json + progress.json and sends
whatever channels you've configured with repo secrets:
  - NTFY_TOPIC                       -> push notification on your phone (free, ntfy app)
  - EMAIL_USER, EMAIL_APP_PASSWORD,  -> email via Gmail
    EMAIL_TO (comma-separated)
  - TWILIO_SID, TWILIO_TOKEN,        -> real SMS (needs a paid, verified Twilio number)
    TWILIO_FROM, SMS_TO
No third-party packages needed.
"""
import base64
import json
import os
import smtplib
import ssl
import sys
import urllib.parse
import urllib.request
from datetime import date, datetime, timedelta
from email.message import EmailMessage
from zoneinfo import ZoneInfo

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TZ = ZoneInfo("America/Chicago")


def load(name, default):
    try:
        with open(os.path.join(ROOT, name), encoding="utf-8") as f:
            return json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        return default


def site_url():
    if os.environ.get("SITE_URL"):
        return os.environ["SITE_URL"]
    repo = os.environ.get("GITHUB_REPOSITORY", "")
    if "/" in repo:
        owner, name = repo.split("/", 1)
        return f"https://{owner.lower()}.github.io/{name}/"
    return ""


def fmt(d):
    return d.strftime("%a ") + f"{d.month}/{d.day}"


def main():
    plan = load("schedule.json", None)
    if not plan:
        sys.exit("schedule.json missing")
    progress = load("progress.json", {})
    status = progress.get("status", progress) if isinstance(progress, dict) else {}

    now = datetime.now(TZ)
    fake = (os.environ.get("FAKE_DATE") or "").strip()
    # Before 5 AM counts as the previous day (bedtime is 3-4 AM)
    today = date.fromisoformat(fake) if fake else (now - timedelta(hours=5)).date()
    slot = (os.environ.get("SLOT") or "auto").strip()
    if slot in ("", "auto"):
        h = now.hour
        slot = "late" if (h >= 22 or h < 5) else "evening" if h >= 16 else "morning"

    days = {d["date"]: d for d in plan["days"]}
    first, last = min(days), max(days)
    if today.isoformat() > last:
        print("Plan is over. You can disable this workflow now.")
        return
    if today.isoformat() < first:
        print("Plan hasn't started yet.")
        return
    day = days.get(today.isoformat())
    if not day:
        print("No plan for today.")
        return

    courses = plan["courses"]
    is_task = lambda b: b.get("kind", "study") == "study"
    name = lambda b: courses.get(b["course"], {}).get("name", b["course"])
    line = lambda b: f"• {name(b)}: {b['title']} ({b.get('time', '')})"

    tasks = [b for b in day["blocks"] if is_task(b)]
    left = [b for b in tasks if status.get(b["id"]) != "done"]
    behind = []
    for d in plan["days"]:
        if d["date"] < today.isoformat():
            for b in d["blocks"]:
                if is_task(b) and b["course"] != "sweep" and not status.get(b["id"]):
                    behind.append((d["date"], b))
    parked = [b for d in plan["days"] for b in d["blocks"] if status.get(b["id"]) == "parked"]
    exams_today = [b for b in day["blocks"] if b.get("kind") == "exam"]

    # Countdown line
    cd = []
    for e in plan["exams"]:
        n = (date.fromisoformat(e["date"]) - today).days
        if n >= 0:
            when = "TODAY" if n == 0 else "tmrw" if n == 1 else f"{n}d"
            cd.append(f"{e['label'].split(' Exam')[0].split(' Final')[0]} {when}")
    countdown = "Countdown: " + " · ".join(cd) if cd else ""

    url = site_url()
    main_left = [b for b in left if b["course"] != "sweep"]
    headline = main_left[0] if main_left else (left[0] if left else None)

    if slot == "morning":
        if not tasks and not exams_today:
            return
        title = f"Today's plan: {fmt(today)}"
        parts = []
        for ex in exams_today:
            parts.append(f"EXAM DAY: {ex['title']}, {ex.get('time', '')}. you got this bro")
        if day.get("note") and not exams_today:
            parts.append(day["note"])
        if left:
            parts.append("yo to stay on track you gotta finish these TODAY bro:\n" + "\n".join(line(b) for b in left))
        else:
            parts.append("you already checked everything off for today?? legend")
        priority = "4" if exams_today else "3"
    elif slot == "evening":
        if not left and not behind:
            return
        title = f"yo you still gotta finish {name(headline)} {headline['title']}" if headline else "catch-up check"
        parts = []
        if left:
            parts.append("halfway check. still not checked off today:\n" + "\n".join(line(b) for b in left))
        priority = "3"
    else:  # late
        if not left and not behind:
            title = "all done today 🔥"
            parts = ["everything for today is checked off. go to sleep bro, tomorrow's plan is ready"]
            priority = "2"
        else:
            title = (f"yo you have to finish {name(headline)} {headline['title']} still bro"
                     if headline else "catch-up check")
            parts = []
            if left:
                parts.append("you MUST finish this tonight to stay on track:\n" + "\n".join(line(b) for b in left)
                             + "\n\nstuck >25 min on one thing? hit Park and move on. don't let one concept eat the night")
            priority = "4"

    if behind:
        parts.append("still owed from earlier days:\n" + "\n".join(
            f"• {fmt(date.fromisoformat(d))}: {name(b)} {b['title']}" for d, b in behind[:8]))
    if parked and slot != "evening":
        parts.append(f"parking lot: {len(parked)} thing(s) parked, clear them in your next sweep")
    if countdown:
        parts.append(countdown)
    if url:
        parts.append(f"check stuff off: {url}")
    body = "\n\n".join(parts)

    print(f"[{slot}] {today} :: {title}\n{body}\n")
    sent = 0
    sent += send_ntfy(title, body, url, priority)
    sent += send_email(title, body)
    sent += send_sms(f"{title}\n\n{body}")
    if not sent:
        print("No channels configured yet. Add repo secrets (see README).")


def send_ntfy(title, body, url, priority):
    topic = os.environ.get("NTFY_TOPIC")
    if not topic:
        return 0
    server = os.environ.get("NTFY_SERVER") or "https://ntfy.sh"
    headers = {
        # HTTP headers must be latin-1; RFC 2047 encode the title
        "Title": "=?UTF-8?B?" + base64.b64encode(title.encode()).decode() + "?=",
        "Priority": priority,
        "Tags": "books",
    }
    if url:
        headers["Click"] = url
    req = urllib.request.Request(f"{server.rstrip('/')}/{topic}", data=body.encode("utf-8"),
                                 headers=headers, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            print("ntfy:", r.status)
        return 1
    except Exception as e:  # noqa: BLE001
        print("ntfy failed:", e)
        return 0


def send_email(title, body):
    user, pw, to = (os.environ.get(k) for k in ("EMAIL_USER", "EMAIL_APP_PASSWORD", "EMAIL_TO"))
    if not (user and pw):
        return 0
    msg = EmailMessage()
    msg["Subject"] = title
    msg["From"] = user
    msg["To"] = to or user
    msg.set_content(body)
    try:
        with smtplib.SMTP_SSL(os.environ.get("SMTP_HOST", "smtp.gmail.com"), 465,
                              context=ssl.create_default_context()) as s:
            s.login(user, pw.replace(" ", ""))
            s.send_message(msg)
        print("email: sent")
        return 1
    except Exception as e:  # noqa: BLE001
        print("email failed:", e)
        return 0


def send_sms(text):
    sid, tok, frm, to = (os.environ.get(k) for k in ("TWILIO_SID", "TWILIO_TOKEN", "TWILIO_FROM", "SMS_TO"))
    if not (sid and tok and frm and to):
        return 0
    data = urllib.parse.urlencode({"From": frm, "To": to, "Body": text[:1500]}).encode()
    req = urllib.request.Request(f"https://api.twilio.com/2010-04-01/Accounts/{sid}/Messages.json", data=data)
    req.add_header("Authorization", "Basic " + base64.b64encode(f"{sid}:{tok}".encode()).decode())
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            print("sms:", r.status)
        return 1
    except Exception as e:  # noqa: BLE001
        print("sms failed:", e)
        return 0


if __name__ == "__main__":
    main()
