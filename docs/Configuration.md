# Configuration

All your configurations will be in a file in the root directory, called `config.json`, which is a copy of `config.example.json`. You can change the values in `config.json` to your liking.

## Values

- `verbose`: `boolean` - If `true`, the application will print out more information.
- `firefox_profile`: `string` - The path to your Firefox profile. This is used to use your Social Media Accounts without having to log in every time you run the application.
- `headless`: `boolean` - If `true`, the application will run in headless mode. This means that the browser will not be visible.
- `ollama_base_url`: `string` - Base URL of your local Ollama server (default: `http://127.0.0.1:11434`).
- `ollama_model`: `string` - Ollama model to use for text generation (e.g. `llama3.2:3b`). If empty, the app queries Ollama at startup and lets you pick from the available models interactively.
- `twitter_language`: `string` - The language that will be used to generate & post tweets.
- `nanobanana2_api_base_url`: `string` - Nano Banana 2 API base URL (default: `https://generativelanguage.googleapis.com/v1beta`).
- `nanobanana2_api_key`: `string` - API key for Nano Banana 2 (Gemini image API). If empty, MPV2 falls back to environment variable `GEMINI_API_KEY`.
- `nanobanana2_model`: `string` - Nano Banana 2 model name (default: `gemini-3.1-flash-image-preview`).
- `nanobanana2_aspect_ratio`: `string` - Aspect ratio for generated images (default: `9:16`).
- `script_format`: `string` - `standard` (default, the original prompt) or `tip`: one specific idea per Short with a hook, the exact prompt/command/feature to copy, a concrete example and a payoff, followed by a second "strict technical editor" pass that fixes factual errors and vague wording. Titles and descriptions are also written for Shorts (short specific title, "Try it:" line).
- `gemini_script_models`: `array` - Gemini models tried in order for `tip` scripts, titles and descriptions; `gemini_text_model` is always the last fallback. Default `["gemini-3-flash-preview"]`.
- `tts_engine`: `string` - `kitten` (default) or `kokoro`, a more natural local voice. For Kokoro run `pip install kokoro-onnx` and download `kokoro-v1.0.onnx` and `voices-v1.0.bin` from https://github.com/thewh1teagle/kokoro-onnx/releases/tag/model-files-v1.0 into `models/kokoro/`.
- `kokoro_voice`: `string` - Kokoro voice, e.g. `am_michael` (default), `am_adam`, `af_heart`, `bm_george`.
- `kokoro_speed`: `number` - Kokoro speaking speed, default `1.1`.
- `visual_style`: `string` - How YouTube Shorts visuals are built. Default is `photos` (one image every few seconds). `cards` splits the script into one scene per sentence: the text LLM picks a layout for each (headline, key point, list, code or prompt example, before/after comparison, or full photo), and the scene is drawn over a blurred Pixabay photo, timed to that sentence, with a slow zoom. A page screenshot, if any, is framed in the first scene. Subtitles move to a band below the cards.
- `caption_style`: `string` - How subtitles are shown. Default is `lines` (Whisper's text, a line at a time). `words` shows two or three words at a time that pop in as they are spoken, spelled as in the script (so "ChatGPT" is not shown as "chat GPT"); Whisper is only used for the timing. Needs `stt_provider` `local_whisper`; on any error it falls back to `lines`.
- `image_provider`: `string` - Where YouTube Shorts visuals come from. Default is `nanobanana2`. Options:
    * `nanobanana2` - AI-generated images via the Gemini image API (needs `nanobanana2_api_key`)
    * `pixabay` - free vertical stock photos from Pixabay (needs `pixabay_api_key`)
- `pixabay_api_key`: `string` - Your Pixabay API key, used when `image_provider` is `pixabay`. Get yours from [here](https://pixabay.com/api/docs/). If empty, MPV2 falls back to environment variable `PIXABAY_API_KEY`.
- `threads`: `number` - The amount of threads that will be used to execute operations, e.g. writing to a file using MoviePy.
- `is_for_kids`: `boolean` - If `true`, the application will upload the video to YouTube Shorts as a video for kids.
- `google_maps_scraper`: `string` - The URL to the Google Maps scraper. This will be used to scrape Google Maps for local businesses. It is recommended to use the default value.
- `zip_url`: `string` - The URL to the ZIP file that contains the to be used Songs for the YouTube Shorts Automater.
- `email`: `object`:
    - `smtp_server`: `string` - Your SMTP server.
    - `smtp_port`: `number` - The port of your SMTP server.
    - `username`: `string` - Your email address.
    - `password`: `string` - Your email password.
- `google_maps_scraper_niche`: `string` - The niche you want to scrape Google Maps for.
- `scraper_timeout`: `number` - The timeout for the Google Maps scraper.
- `outreach_message_subject`: `string` - The subject of your outreach message. `{{COMPANY_NAME}}` will be replaced with the company name.
- `outreach_message_body_file`: `string` - The file that contains the body of your outreach message, should be HTML. `{{COMPANY_NAME}}` will be replaced with the company name.
- `stt_provider`: `string` - Provider for subtitle transcription. Default is `local_whisper`. Options:
    * `local_whisper`
    * `third_party_assemblyai`
- `whisper_model`: `string` - Whisper model for local transcription (for example `base`, `small`, `medium`, `large-v3`).
- `whisper_device`: `string` - Device for local Whisper (`auto`, `cpu`, `cuda`).
- `whisper_compute_type`: `string` - Compute type for local Whisper (`int8`, `float16`, etc.).
- `assembly_ai_api_key`: `string` - Your Assembly AI API key. Get yours from [here](https://www.assemblyai.com/app/).
- `tts_voice`: `string` - Voice for KittenTTS text-to-speech. Default is `Jasper`. Options: `Bella`, `Jasper`, `Luna`, `Bruno`, `Rosie`, `Hugo`, `Kiki`, `Leo`.
- `font`: `string` - The font that will be used to generate images. This should be a `.ttf` file in the `fonts/` directory.
- `imagemagick_path`: `string` - The path to the ImageMagick binary. This is used by MoviePy to manipulate images. Install ImageMagick from [here](https://imagemagick.org/script/download.php) and set the path to the `magick.exe` on Windows, or on Linux/MacOS the path to `convert` (usually /usr/bin/convert).
- `script_sentence_length`: `number` - The number of sentences in the generated video script (default: `4`).
- `script_instructions`: `string` - Extra instructions added to every YouTube script prompt, e.g. target audience, hook and call to action (default: empty).
- `script_outro`: `string` - A closing sentence appended to every YouTube script if the model left it out, e.g. `Follow for daily AI tips.` (default: empty).
- `topics_file`: `string` - Topic queue for scheduled Shorts, relative to the project root (default: `topics.txt`). One topic per line, `#` starts a comment, and `topic | https://url` also shows a screenshot of that page in the video. Add `| facts: first fact; second fact` to give the script checked facts it must stick to, for things the LLM may not know yet, such as new model versions. Used topics are removed from the file and logged in `.mp/used_topics.json`.
- `text_provider`: `string` - Who writes scripts, titles, descriptions and image search terms: `ollama` (default, local) or `gemini` (Gemini free text tier via `gemini_text_model`, falling back to Ollama when Gemini is unavailable).
- `gemini_text_model`: `string` - Gemini text model used to pick AI news stories (default: `gemini-3.5-flash-lite`, available on the free tier). Uses `gemini_api_key`, then `nanobanana2_api_key`, then `GEMINI_API_KEY`. If Gemini is unavailable, the local Ollama model is used.
- `news_feeds`: `string[]` - Optional RSS/Atom feeds that AI news stories are picked from. Defaults to TechCrunch AI, The Verge AI, Ars Technica AI, the OpenAI news feed and the Google AI blog.
- `min_video_duration` / `max_video_duration`: `number` - Allowed voiceover length in seconds for YouTube Shorts (default: `0`, no limit). When set, MPV2 regenerates the script (up to 5 attempts) until the voiceover fits, then uses the closest attempt.
- `post_bridge`: `object`:
    - `enabled`: `boolean` - Enables Post Bridge cross-posting after successful YouTube uploads.
    - `api_key`: `string` - Your Post Bridge API key. If empty, MPV2 falls back to `POST_BRIDGE_API_KEY`.
    - `platforms`: `string[]` - Platforms to target. Supported values in v1 are `tiktok` and `instagram`.
    - `account_ids`: `number[]` - Optional fixed Post Bridge account IDs to avoid account-selection prompts.
    - `auto_crosspost`: `boolean` - If `true`, cross-post automatically after a successful YouTube upload. If `false`, interactive runs ask and cron runs skip.

## Example

```json
{
  "verbose": true,
  "firefox_profile": "",
  "headless": false,
  "ollama_base_url": "http://127.0.0.1:11434",
  "ollama_model": "",
  "twitter_language": "English",
  "nanobanana2_api_base_url": "https://generativelanguage.googleapis.com/v1beta",
  "nanobanana2_api_key": "",
  "nanobanana2_model": "gemini-3.1-flash-image-preview",
  "nanobanana2_aspect_ratio": "9:16",
  "visual_style": "photos",
  "caption_style": "lines",
  "image_provider": "nanobanana2",
  "pixabay_api_key": "",
  "threads": 2,
  "zip_url": "",
  "is_for_kids": false,
  "google_maps_scraper": "https://github.com/gosom/google-maps-scraper/archive/refs/tags/v0.9.7.zip",
  "email": {
    "smtp_server": "smtp.gmail.com",
    "smtp_port": 587,
    "username": "",
    "password": ""
  },
  "google_maps_scraper_niche": "",
  "scraper_timeout": 300,
  "outreach_message_subject": "I have a question...",
  "outreach_message_body_file": "outreach_message.html",
  "stt_provider": "local_whisper",
  "whisper_model": "base",
  "whisper_device": "auto",
  "whisper_compute_type": "int8",
  "assembly_ai_api_key": "",
  "tts_voice": "Jasper",
  "font": "bold_font.ttf",
  "imagemagick_path": "Path to magick.exe or on linux/macOS just /usr/bin/convert",
  "script_sentence_length": 4,
  "min_video_duration": 0,
  "max_video_duration": 0,
  "script_instructions": "",
  "script_outro": "",
  "topics_file": "topics.txt",
  "text_provider": "ollama",
  "gemini_text_model": "gemini-3.5-flash-lite",
  "post_bridge": {
    "enabled": false,
    "api_key": "",
    "platforms": ["tiktok", "instagram"],
    "account_ids": [],
    "auto_crosspost": false
  }
}
```

## Environment Variable Fallbacks

- `GEMINI_API_KEY`: used when `nanobanana2_api_key` is empty.
- `PIXABAY_API_KEY`: used when `pixabay_api_key` is empty.
- `POST_BRIDGE_API_KEY`: used when `post_bridge.api_key` is empty.

Example:

```bash
export GEMINI_API_KEY="your_api_key_here"
export POST_BRIDGE_API_KEY="your_post_bridge_api_key_here"
```

See [PostBridge.md](./PostBridge.md) for the full Post Bridge setup and behavior details.
