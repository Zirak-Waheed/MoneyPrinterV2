"""
A plain-text queue of video topics, consumed top to bottom.

Each non-empty line of the topics file (default: topics.txt in the project
root) is one Short. Lines starting with # are comments. A line may end with
" | https://..." to show a screenshot of that page in the video. Used topics
are removed from the file and logged in .mp/used_topics.json.
"""
import os
import json

from datetime import datetime

from status import *
from config import ROOT_DIR, get_topics_file

USED_PATH = os.path.join(ROOT_DIR, ".mp", "used_topics.json")


def _topics_path() -> str:
    path = get_topics_file()
    return path if os.path.isabs(path) else os.path.join(ROOT_DIR, path)


def remaining_topics() -> int:
    """
    Returns:
        count (int): How many topics are still queued.
    """
    path = _topics_path()
    if not os.path.exists(path):
        return 0
    with open(path, "r") as file:
        return sum(1 for line in file if line.strip() and not line.strip().startswith("#"))


def next_topic():
    """
    Takes the next topic off the queue.

    Returns:
        topic (dict | None): {"topic": str, "url": str | None}, or None if empty.
    """
    path = _topics_path()
    if not os.path.exists(path):
        return None

    with open(path, "r") as file:
        lines = file.readlines()

    for index, line in enumerate(lines):
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue

        topic, _, url = stripped.partition("|")
        entry = {"topic": topic.strip(), "url": url.strip() or None}

        with open(path, "w") as file:
            file.writelines(lines[:index] + lines[index + 1:])

        try:
            with open(USED_PATH, "r") as file:
                used = json.load(file)
        except Exception:
            used = []
        used.append({**entry, "date": datetime.now().strftime("%Y-%m-%d %H:%M:%S")})
        with open(USED_PATH, "w") as file:
            json.dump(used, file, indent=2)

        success(f" => Queued topic: {entry['topic']} ({remaining_topics()} left)")
        return entry

    return None
