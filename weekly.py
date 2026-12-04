"""Weekly reels: the same videos posted again every week (Surah Al-Kahf, parts 1 and 2, on Fridays).

The videos live in the GitHub release tagged 'weekly', which nothing ever cleans up.
state/weekly.json holds their captions and every time they went out.

    python3 weekly.py which "<cron string>"     # (CI) the id that this Friday schedule posts
    python3 weekly.py post <id> --url <mp4 url> [--cover-url <jpg url>] [--out rec.json]  # (CI) publish to Instagram
    python3 weekly.py due                       # (CI) the parts this Friday still needs, in order ("" if none / not Friday)
    python3 weekly.py wait                      # (CI) sleep until each Friday's first post time (14:00 Tunisia)
    python3 weekly.py record <rec.json>         # (CI) add a post record to state/weekly.json
"""
import argparse
import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pipeline

WEEKLY = Path(__file__).parent / "state" / "weekly.json"
TN = timezone(timedelta(hours=1))  # Tunisia, no summer time


def load():
    return json.loads(WEEKLY.read_text())


def cmd_which(args):
    for it in load()["items"]:
        if it["cron"] == args.cron or it["id"] == args.cron:
            print(it["id"])
            return
    sys.exit(f"no weekly reel for {args.cron!r}")


def tn_now():
    return datetime.now(TN)


def cmd_due(args):
    """The weekly parts not yet posted today (Tunisia date), in order. Nothing unless it is Friday in Tunisia."""
    t = tn_now()
    w = load()
    if t.weekday() != 4:
        return
    today = t.strftime("%Y-%m-%d")
    done = {p["id"] for p in w.get("posted", [])
            if datetime.fromisoformat(p["at"]).astimezone(TN).strftime("%Y-%m-%d") == today}
    print(" ".join(i["id"] for i in w["items"] if i["id"] not in done))


def cmd_wait(args):
    """Sleep until the first part's time (14:00 Tunisia), when started early to be ready on the minute."""
    import time
    first = load()["items"][0]["time"]
    t = tn_now()
    at = t.replace(hour=int(first[:2]), minute=int(first[3:]), second=0, microsecond=0)
    if at > t:
        print(f"waiting {int((at - t).total_seconds())} s until {first} Tunisia")
        time.sleep((at - t).total_seconds())


def cmd_record(args):
    rec = json.loads(Path(args.file).read_text())
    w = load()
    if not any(p.get("ig_media_id") == rec.get("ig_media_id") for p in w.get("posted", [])):
        w.setdefault("posted", []).append(rec)
    WEEKLY.write_text(json.dumps(w, indent=2, ensure_ascii=False) + "\n")


def cmd_post(args):
    import os
    import time
    w = load()
    it = next(i for i in w["items"] if i["id"] == args.id)
    user = os.environ["IG_USER_ID"]
    extra = {"cover_url": args.cover_url} if args.cover_url else {}
    c = pipeline.ig("POST", f"{user}/media", media_type="REELS", video_url=args.url,
                    caption=it["caption"], share_to_feed="true", **extra)
    for _ in range(120):  # long videos take a while to process (up to ~20 min)
        st = pipeline.ig("GET", c["id"], fields="status_code,status")
        print("status", st.get("status_code"))
        if st.get("status_code") == "FINISHED":
            break
        if st.get("status_code") in ("ERROR", "EXPIRED"):
            sys.exit(f"Instagram could not process the video: {st}")
        time.sleep(10)
    else:
        sys.exit("timed out waiting for Instagram to process the video")
    pub = pipeline.publish(user, c["id"])
    link = pipeline.ig("GET", pub["id"], fields="permalink").get("permalink")
    rec = {"id": it["id"], "at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
           "ig_media_id": pub["id"], "permalink": link}
    if args.out:
        Path(args.out).write_text(json.dumps(rec))
    else:
        w.setdefault("posted", []).append(rec)
        WEEKLY.write_text(json.dumps(w, indent=2, ensure_ascii=False) + "\n")
    print("posted", link)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("which").add_argument("cron")
    p = sub.add_parser("post"); p.add_argument("id"); p.add_argument("--url", required=True); p.add_argument("--cover-url"); p.add_argument("--out")
    sub.add_parser("due"); sub.add_parser("wait")
    sub.add_parser("record").add_argument("file")
    a = ap.parse_args()
    globals()[f"cmd_{a.cmd}"](a)
