# YouTube Shorts Automater

MPV2 uses a similar implementation of V1 (see [MPV1](https://github.com/FujiwaraChoki/MoneyPrinter)), to generate Video-Files and upload them to YouTube Shorts.

In contrast to V1, V2 uses AI generated images as the visuals for the video, instead of using stock footage. This makes the videos more unique and less likely to be flagged by YouTube. V2 also supports music right from the get-go.

## Relevant Configuration

In your `config.json`, you need the following attributes filled out, so that the bot can function correctly.

```json
{
  "firefox_profile": "The path to your Firefox profile (used to log in to YouTube)",
  "headless": true,
  "ollama_model": "The Ollama model used to write the script (empty = pick at startup)",
  "image_provider": "nanobanana2 (AI images) or pixabay (stock photos)",
  "nanobanana2_api_key": "Gemini API key, required when image_provider is nanobanana2",
  "pixabay_api_key": "Pixabay API key, required when image_provider is pixabay",
  "imagemagick_path": "/usr/bin/convert",
  "threads": 4,
  "is_for_kids": true
}
```

With `image_provider` set to `pixabay`, the LLM writes short stock photo search queries instead of AI image prompts, and MPV2 downloads a matching vertical photo from Pixabay for each one.

## Custom Topics

By default, MPV2 asks the LLM to come up with a video idea based on the account's niche. If you already know what the Short should be about, pick **Upload Short with custom topic** from the YouTube menu instead of **Upload Short**.

You will be prompted for the topic / video idea, e.g. `Why index funds beat stock picking`. The topic generation step is skipped and your text is used as the subject for the script, title, description and image prompts. Everything else (script, metadata, images, voiceover, subtitles, upload, Post Bridge cross-post) works exactly the same.

Leaving the topic empty returns you to the menu without generating anything.

## Prepare and schedule several Shorts at once

`scripts/schedule_shorts.sh` makes several Shorts in one run and uploads them with YouTube Studio's **Schedule** option, so YouTube publishes them later and nothing has to keep running:

```bash
scripts/schedule_shorts.sh                    # 3 Shorts, 3 hours apart, first one ~1 hour from now
scripts/schedule_shorts.sh --start 18:00      # 18:00, 21:00 and 00:00
scripts/schedule_shorts.sh --count 2 --gap 4  # 2 Shorts, 4 hours apart
scripts/schedule_shorts.sh --prepare-only     # make the videos to preview them, no upload
```

By default the topics come from `queue,news,queue` (see below); change this with `--sources`. Times are entered in YouTube Studio's scheduler, which uses the channel's time zone. If scheduling a video fails, it is left as a private draft and a screenshot of the failed step is saved in `logs/`. Each run's output is saved to `logs/schedule-<date>.log`.

Prepared videos wait in `pending/` until they are scheduled. After a failed upload (or after `--prepare-only`), `scripts/schedule_shorts.sh --upload-pending` (`make retry`) schedules those exact videos without making them again.

## Scheduled Shorts (topic queue, AI news, screenshots)

`scripts/run_scheduled_short.sh <account_uuid> <ollama_model> <source>` generates and uploads one Short and is meant to be called from `crontab`. Output goes to `logs/youtube-cron.log`, and a lock prevents overlapping runs.

- `queue` takes the next line of `topics.txt` (see `topics_file`). A line can end with ` | https://...` to open the video with a screenshot of that page, taken in a fresh, logged-out browser profile. A line can also carry checked facts, separated by semicolons: `topic | https://... | facts: Fact one; Fact two`. The script then uses only those facts for model names, versions, features, prices and plans; model versions that are not in the topic or facts are removed from the script, title and description.
- `news` picks a recent AI story from public RSS feeds (`news_feeds`). Gemini (`gemini_text_model`, free text tier) chooses the story and extracts the facts the script must stick to, and the article is shown as a screenshot. Covered stories are remembered in `.mp/news_history.json`.
- `auto` generates an idea from the account niche, as before.

Each source falls back to the other (`queue` → `news`, `news` → `queue`) before using the niche. Example crontab for three Shorts a day:

```cron
0 8 * * *   /path/to/MoneyPrinterV2/scripts/run_scheduled_short.sh <account_uuid> qwen2:7b queue
0 13 * * *  /path/to/MoneyPrinterV2/scripts/run_scheduled_short.sh <account_uuid> qwen2:7b news
30 19 * * * /path/to/MoneyPrinterV2/scripts/run_scheduled_short.sh <account_uuid> qwen2:7b queue
```

Set `headless` to `true` for cron runs, and use a dedicated copy of the logged-in Firefox profile so browsing in your own Firefox never locks it.

## Roadmap

Here are some features that are planned for the future:

- [ ] Subtitles (using either AssemblyAI or locally assembling them)
