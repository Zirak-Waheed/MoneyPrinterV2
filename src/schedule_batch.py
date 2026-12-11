"""
Prepares several YouTube Shorts in one go and schedules them on YouTube,
spaced a few hours apart. YouTube publishes them at those times, so nothing
has to keep running afterwards.

Run from the project root (or use scripts/schedule_shorts.sh):

    python src/schedule_batch.py                      # 3 Shorts, 3 hours apart, first in ~1 hour
    python src/schedule_batch.py --start 18:00        # first one today/tomorrow at 18:00
    python src/schedule_batch.py --count 2 --gap 4
    python src/schedule_batch.py --sources queue,news,queue
    python src/schedule_batch.py --upload-pending     # retry Shorts that were made but not uploaded

Sources: "queue" = next line of topics.txt, "news" = latest AI news story
(picked by Gemini), "auto" = idea from the account niche.

Prepared videos are kept in pending/ until they are scheduled, so a failed
upload can be retried with --upload-pending without making them again.
"""
import os
import sys
import json
import shutil
import argparse
import traceback

from datetime import datetime, timedelta

from status import *
from cache import get_accounts
from config import ROOT_DIR, get_ollama_model
from llm_provider import select_model
from classes.Tts import TTS
from classes.YouTube import YouTube
from cron import choose_youtube_topic, remove_old_temp_files

MIN_LEAD = timedelta(minutes=20)

# Kept outside .mp, because the interactive app deletes every non-JSON file there.
PENDING_DIR = os.path.join(ROOT_DIR, "pending")
PENDING_FILE = os.path.join(PENDING_DIR, "pending.json")


def load_pending() -> list:
    """Returns the Shorts that were prepared but not scheduled yet."""
    try:
        with open(PENDING_FILE) as file:
            return json.load(file)
    except (OSError, ValueError):
        return []


def save_pending(items: list) -> None:
    os.makedirs(PENDING_DIR, exist_ok=True)
    with open(PENDING_FILE, "w") as file:
        json.dump(items, file, indent=2)


def park_video(youtube, account_id: str) -> None:
    """Moves a prepared video to pending/ and records it, so it survives a failed upload."""
    os.makedirs(PENDING_DIR, exist_ok=True)
    target = os.path.join(PENDING_DIR, os.path.basename(youtube.video_path))
    shutil.move(youtube.video_path, target)
    youtube.video_path = target
    items = load_pending()
    items.append({
        "account_id": account_id,
        "title": youtube.metadata["title"],
        "description": youtube.metadata["description"],
        "video_path": target,
        "prepared_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
    })
    save_pending(items)


def unpark_video(video_path: str) -> None:
    """Removes a scheduled video from pending/."""
    save_pending([item for item in load_pending() if item["video_path"] != video_path])
    try:
        os.remove(video_path)
    except OSError:
        pass


def pending_for(account: dict) -> list:
    """Builds YouTube objects for this account's pending Shorts whose files still exist."""
    videos = []
    for item in load_pending():
        if item["account_id"] != account["id"]:
            continue
        if not os.path.exists(item["video_path"]):
            warning(f"Skipping '{item['title']}': {item['video_path']} no longer exists.")
            save_pending([i for i in load_pending() if i["video_path"] != item["video_path"]])
            continue
        youtube = YouTube(account["id"], account["nickname"], account["firefox_profile"],
                          account["niche"], account["language"], launch_browser=False)
        youtube.metadata = {"title": item["title"], "description": item["description"]}
        youtube.video_path = item["video_path"]
        videos.append(youtube)
    return videos


def round_up_quarter(moment: datetime) -> datetime:
    """Rounds up to the next quarter hour (YouTube's schedule picker steps)."""
    moment = moment.replace(second=0, microsecond=0)
    extra = (15 - moment.minute % 15) % 15
    return moment + timedelta(minutes=extra)


def parse_start(value: str | None) -> datetime:
    """
    Parses --start ("HH:MM" or "YYYY-MM-DD HH:MM"); defaults to ~1 hour from now.
    A bare time that has already passed today means tomorrow.
    """
    now = datetime.now()
    if not value:
        return round_up_quarter(now + timedelta(hours=1))

    for fmt in ("%Y-%m-%d %H:%M", "%H:%M"):
        try:
            parsed = datetime.strptime(value, fmt)
            break
        except ValueError:
            continue
    else:
        raise SystemExit(f'Invalid --start "{value}". Use HH:MM or "YYYY-MM-DD HH:MM".')

    if fmt == "%H:%M":
        parsed = now.replace(hour=parsed.hour, minute=parsed.minute, second=0, microsecond=0)
        if parsed < now + MIN_LEAD:
            parsed += timedelta(days=1)
    return round_up_quarter(parsed)


def pick_account(account_id: str | None) -> dict:
    accounts = get_accounts("youtube")
    if account_id:
        for account in accounts:
            if account["id"] == account_id:
                return account
        raise SystemExit(f"No YouTube account with id {account_id} in .mp/youtube.json.")
    if len(accounts) == 1:
        return accounts[0]
    raise SystemExit("Several YouTube accounts found; pass --account <uuid>.")


def main() -> int:
    parser = argparse.ArgumentParser(description="Prepare and schedule YouTube Shorts.")
    parser.add_argument("--count", type=int, default=3, help="number of Shorts (default 3)")
    parser.add_argument("--gap", type=float, default=3, help="hours between Shorts (default 3)")
    parser.add_argument("--start", help='first publish time, "HH:MM" or "YYYY-MM-DD HH:MM" (default: ~1 hour from now)')
    parser.add_argument("--sources", default="queue,news,queue",
                        help="comma-separated topic sources, repeated as needed (default queue,news,queue)")
    parser.add_argument("--account", help="YouTube account uuid (default: the only account)")
    parser.add_argument("--model", help="Ollama model for fallback text generation (default: ollama_model in config.json)")
    parser.add_argument("--prepare-only", action="store_true",
                        help="only make the videos (to preview them), do not upload")
    parser.add_argument("--upload-pending", action="store_true",
                        help="do not make new videos; schedule the ones in pending/ (e.g. after a failed upload)")
    args = parser.parse_args()

    start = parse_start(args.start)
    if start < datetime.now() + MIN_LEAD:
        raise SystemExit("The first publish time must be at least 20 minutes from now.")
    account = pick_account(args.account)

    if args.upload_pending:
        prepared = pending_for(account)
        if not prepared:
            info("No pending Shorts to upload.")
            return 0
        times = [start + timedelta(hours=args.gap * i) for i in range(len(prepared))]
        info(f"Scheduling {len(prepared)} pending Shorts for '{account['nickname']}' at: "
             + ", ".join(t.strftime("%a %H:%M") for t in times))
        return upload_all(prepared, times)

    times = [start + timedelta(hours=args.gap * i) for i in range(args.count)]
    sources = [s.strip().lower() for s in args.sources.split(",") if s.strip()] or ["auto"]

    model = args.model or get_ollama_model()
    if not model:
        raise SystemExit("Set ollama_model in config.json or pass --model.")
    select_model(model)

    waiting = len(pending_for(account))
    if waiting:
        warning(f"{waiting} earlier Shorts are still waiting in pending/. "
                "Upload them with: make retry (or --upload-pending).")

    info(f"Preparing {args.count} Shorts for '{account['nickname']}', publishing at: "
         + ", ".join(t.strftime("%a %H:%M") for t in times))

    remove_old_temp_files()
    tts = TTS()

    # 1. Prepare all videos first (no browser needed).
    prepared = []
    for index in range(args.count):
        source = sources[index % len(sources)]
        info(f"\n===== Preparing Short {index + 1}/{args.count} (source: {source}) =====")
        try:
            topic, screenshot_url, facts, facts_kind = choose_youtube_topic(source)
            youtube = YouTube(account["id"], account["nickname"], account["firefox_profile"],
                              account["niche"], account["language"], launch_browser=False)
            youtube.generate_video(tts, topic=topic, screenshot_url=screenshot_url, facts=facts,
                                   facts_kind=facts_kind)
            park_video(youtube, account["id"])
            prepared.append(youtube)
            success(f"Prepared: {youtube.metadata['title']}")
        except Exception as e:
            error(f"Could not prepare Short {index + 1}: {e}")
            traceback.print_exc()

    if not prepared:
        error("No Shorts were prepared, nothing to schedule.")
        return 1

    if args.prepare_only:
        print("\n========== PREPARED (not uploaded) ==========")
        for youtube in prepared:
            print(f"- {youtube.metadata['title']}\n  {youtube.video_path}")
        print("Note: queue/news topics used here are marked as used.")
        print("To schedule these exact videos later, run: make retry (or --upload-pending).")
        return 0

    return upload_all(prepared, times)


def upload_all(prepared: list, times: list) -> int:
    """Uploads and schedules the prepared Shorts; returns the exit code."""
    # If preparing took long enough that the first slot is too close, shift all.
    earliest = round_up_quarter(datetime.now() + timedelta(minutes=30))
    if times[0] < earliest:
        shift = earliest - times[0]
        times = [t + shift for t in times]
        warning("Preparing took longer than expected; moved the schedule to: "
                + ", ".join(t.strftime("%a %H:%M") for t in times))

    results = []
    shift = timedelta(0)
    for youtube, publish_at in zip(prepared, times):
        # Keep each slot in the future even if an earlier upload was slow
        # (or the computer slept); later slots move by the same amount.
        publish_at += shift
        earliest = round_up_quarter(datetime.now() + MIN_LEAD)
        if publish_at < earliest:
            shift += earliest - publish_at
            publish_at = earliest
            warning(f"That slot has passed; moving this and the following Shorts by {shift}.")
        info(f"\n===== Uploading '{youtube.metadata['title']}' for {publish_at:%a %d %b %H:%M} =====")
        try:
            youtube.open_browser()
            ok = youtube.upload_video(publish_at=publish_at)
        except Exception as e:
            error(f"Upload failed: {e}")
            ok = False
        if ok:
            unpark_video(youtube.video_path)
        results.append((youtube, publish_at, ok))

    print("\n================ SUMMARY ================")
    for youtube, publish_at, ok in results:
        status_text = f"scheduled {publish_at:%a %d %b %H:%M}" if ok else "FAILED (left as a private draft if it was uploaded)"
        print(f"- {youtube.metadata['title']}\n  {status_text}  {getattr(youtube, 'uploaded_video_url', '')}")
    print("=========================================")
    print("Check them in YouTube Studio > Content (the Visibility column shows the schedule).")
    if not all(ok for _, _, ok in results):
        print("Failed videos are kept in pending/. Retry them with: make retry")

    return 0 if all(ok for _, _, ok in results) else 1


if __name__ == "__main__":
    sys.exit(main())
