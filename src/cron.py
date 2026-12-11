# RUN THIS N AMOUNT OF TIMES
import os
import sys
import time

from status import *
from cache import get_accounts
from config import get_verbose, ROOT_DIR
from classes.Tts import TTS
from classes.Twitter import Twitter
from classes.YouTube import YouTube
from llm_provider import select_model
from post_bridge_integration import maybe_crosspost_youtube_short


def remove_old_temp_files(max_age_hours: int = 24) -> None:
    """Deletes non-JSON files in .mp older than max_age_hours (old renders)."""
    mp_dir = os.path.join(ROOT_DIR, ".mp")
    cutoff = time.time() - max_age_hours * 3600
    for name in os.listdir(mp_dir):
        path = os.path.join(mp_dir, name)
        if os.path.isfile(path) and not name.endswith(".json") and os.path.getmtime(path) < cutoff:
            os.remove(path)


def choose_youtube_topic(source: str):
    """
    Picks the next Short's topic.

    Args:
        source (str): "queue" (topics.txt first, then news), "news" (latest AI
            news first, then topics.txt) or "auto" (LLM idea from the niche).

    Returns:
        (topic, screenshot_url, facts, facts_kind): topic None means "generate
            from niche"; facts_kind is "news" for news stories and "guide" for
            facts written in topics.txt.
    """
    from news import pick_news_story
    from topic_queue import next_topic

    def from_queue():
        entry = next_topic()
        return (entry["topic"], entry["url"], entry["facts"], "guide") if entry else None

    def from_news():
        story = pick_news_story()
        return (story["topic"], story["url"], story["facts"], "news") if story else None

    order = {"queue": [from_queue, from_news], "news": [from_news, from_queue]}.get(source, [])
    for pick in order:
        try:
            chosen = pick()
        except Exception as e:
            warning(f"Topic source failed: {e}")
            chosen = None
        if chosen:
            return chosen
    return (None, None, None, None)

def main():
    """Main function to post content to Twitter or upload videos to YouTube.

    This function determines its operation based on command-line arguments:
    - If the purpose is "twitter", it initializes a Twitter account and posts a message.
    - If the purpose is "youtube", it initializes a YouTube account, generates a video with TTS, and uploads it.

    Command-line arguments:
        sys.argv[1]: A string indicating the purpose, either "twitter" or "youtube".
        sys.argv[2]: A string representing the account UUID.
        sys.argv[3]: The Ollama model name.
        sys.argv[4]: (YouTube, optional) topic source: queue, news or auto (default).

    The function also handles verbose output based on user settings and reports success or errors as appropriate.

    Args:
        None. The function uses command-line arguments accessed via sys.argv.

    Returns:
        None. The function performs operations based on the purpose and account UUID and does not return any value."""
    purpose = str(sys.argv[1])
    account_id = str(sys.argv[2])
    model = str(sys.argv[3]) if len(sys.argv) > 3 else None
    topic_source = str(sys.argv[4]).lower() if len(sys.argv) > 4 else "auto"

    if model:
        select_model(model)
    else:
        error("No Ollama model specified. Pass model name as third argument.")
        sys.exit(1)

    verbose = get_verbose()

    if purpose == "twitter":
        accounts = get_accounts("twitter")

        if not account_id:
            error("Account UUID cannot be empty.")

        for acc in accounts:
            if acc["id"] == account_id:
                if verbose:
                    info("Initializing Twitter...")
                twitter = Twitter(
                    acc["id"],
                    acc["nickname"],
                    acc["firefox_profile"],
                    acc["topic"]
                )
                twitter.post()
                if verbose:
                    success("Done posting.")
                break
    elif purpose == "youtube":
        info(f"=== YouTube cron run started {time.strftime('%Y-%m-%d %H:%M:%S')} (source: {topic_source}) ===")
        remove_old_temp_files()
        tts = TTS()

        accounts = get_accounts("youtube")

        if not account_id:
            error("Account UUID cannot be empty.")

        for acc in accounts:
            if acc["id"] == account_id:
                if verbose:
                    info("Initializing YouTube...")
                youtube = YouTube(
                    acc["id"],
                    acc["nickname"],
                    acc["firefox_profile"],
                    acc["niche"],
                    acc["language"]
                )
                topic, screenshot_url, facts, facts_kind = choose_youtube_topic(topic_source)
                youtube.generate_video(
                    tts, topic=topic, screenshot_url=screenshot_url, facts=facts,
                    facts_kind=facts_kind,
                )
                upload_success = youtube.upload_video()
                if upload_success:
                    if verbose:
                        success("Uploaded Short.")
                    maybe_crosspost_youtube_short(
                        video_path=youtube.video_path,
                        title=youtube.metadata.get("title", ""),
                        interactive=False,
                    )
                else:
                    warning("YouTube upload failed. Skipping Post Bridge cross-post.")
                break
    else:
        error("Invalid Purpose, exiting...")
        sys.exit(1)

if __name__ == "__main__":
    main()
