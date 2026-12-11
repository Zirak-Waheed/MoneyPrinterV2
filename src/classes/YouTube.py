import re
import base64
import json
import time
import os
import random
import shutil
import requests
import assemblyai as aai

from utils import *
from cache import *
from .Tts import TTS
from llm_provider import generate_text, generate_script_text
from config import *
from status import *
from uuid import uuid4
from constants import *
from typing import List
from moviepy.editor import *
from termcolor import colored
from selenium_firefox import *
from selenium import webdriver
from moviepy.video.fx.all import crop
from moviepy.config import change_settings
from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys
from selenium.common.exceptions import ElementClickInterceptedException
from selenium.webdriver.firefox.service import Service
from selenium.webdriver.firefox.options import Options
from moviepy.video.tools.subtitles import SubtitlesClip
from webdriver_manager.firefox import GeckoDriverManager
from datetime import datetime
import numpy as np
from PIL import Image
import scenes as scene_cards
import captions

# MoviePy 1.x resizes with Image.ANTIALIAS, which Pillow 10 removed (renamed LANCZOS).
if not hasattr(Image, "ANTIALIAS"):
    Image.ANTIALIAS = Image.LANCZOS

# Set ImageMagick Path
change_settings({"IMAGEMAGICK_BINARY": get_imagemagick_path()})


# Pixabay photos with these tags never fit a tech channel (e.g. "monitor"
# matching monitor lizards, "tablet" matching pills).
PIXABAY_BLOCKED_TAGS = {
    "animal", "animals", "lizard", "reptile", "monitor lizard", "dog", "cat",
    "bird", "insect", "snake", "wildlife", "zoo", "pills", "pill", "medicine",
    "medication", "drug", "drugs", "capsule", "capsules", "syringe", "weapon",
    "gun", "knife", "blood", "anatomy", "nude", "bikini", "lingerie",
}


class YouTube:
    """
    Class for YouTube Automation.

    Steps to create a YouTube Short:
    1. Generate a topic [DONE]
    2. Generate a script [DONE]
    3. Generate metadata (Title, Description, Tags) [DONE]
    4. Generate AI Image Prompts [DONE]
    4. Generate Images based on generated Prompts [DONE]
    5. Convert Text-to-Speech [DONE]
    6. Show images each for n seconds, n: Duration of TTS / Amount of images [DONE]
    7. Combine Concatenated Images with the Text-to-Speech [DONE]
    """

    def __init__(
        self,
        account_uuid: str,
        account_nickname: str,
        fp_profile_path: str,
        niche: str,
        language: str,
        launch_browser: bool = True,
    ) -> None:
        """
        Constructor for YouTube Class.

        Args:
            account_uuid (str): The unique identifier for the YouTube account.
            account_nickname (str): The nickname for the YouTube account.
            fp_profile_path (str): Path to the firefox profile that is logged into the specificed YouTube Account.
            niche (str): The niche of the provided YouTube Channel.
            language (str): The language of the Automation.
            launch_browser (bool): Open Firefox now. Pass False to only
                generate videos and call open_browser() before uploading.

        Returns:
            None
        """
        self._account_uuid: str = account_uuid
        self._account_nickname: str = account_nickname
        self._fp_profile_path: str = fp_profile_path
        self._niche: str = niche
        self._language: str = language

        self.images = []
        self._used_pixabay_ids = set()
        self.facts = []
        self.facts_kind = "news"

        if not os.path.isdir(self._fp_profile_path):
            raise ValueError(
                f"Firefox profile path does not exist or is not a directory: {self._fp_profile_path}"
            )

        if launch_browser:
            self.open_browser()

    def open_browser(self) -> None:
        """
        Starts Firefox with the account's (logged-in) profile.

        Returns:
            None
        """
        # Initialize the Firefox profile
        self.options: Options = Options()

        # Set headless state of browser
        if get_headless():
            self.options.add_argument("--headless")

        self.options.add_argument("-profile")
        self.options.add_argument(self._fp_profile_path)

        # Set the service
        self.service: Service = Service(GeckoDriverManager().install())

        # Initialize the browser
        self.browser: webdriver.Firefox = webdriver.Firefox(
            service=self.service, options=self.options
        )
        # Headless Firefox starts with a tiny window, which switches YouTube
        # Studio to its narrow layout; use a normal desktop size.
        self.browser.set_window_size(1920, 1080)

    @property
    def niche(self) -> str:
        """
        Getter Method for the niche.

        Returns:
            niche (str): The niche
        """
        return self._niche

    @property
    def language(self) -> str:
        """
        Getter Method for the language to use.

        Returns:
            language (str): The language
        """
        return self._language

    def generate_response(self, prompt: str, model_name: str = None) -> str:
        """
        Generates an LLM Response based on a prompt and the user-provided model.

        Args:
            prompt (str): The prompt to use in the text generation.

        Returns:
            response (str): The generated AI Repsonse.
        """
        return generate_text(prompt, model_name=model_name)

    def generate_topic(self) -> str:
        """
        Generates a topic based on the YouTube Channel niche.

        Returns:
            topic (str): The generated topic.
        """
        completion = self.generate_response(
            f"Please generate a specific video idea that takes about the following topic: {self.niche}. Make it exactly one sentence. Only return the topic, nothing else."
        )

        if not completion:
            error("Failed to generate Topic.")

        self.subject = completion

        return completion

    def generate_script(self) -> str:
        """
        Generate a script for a video, depending on the subject of the video, the number of paragraphs, and the AI model.

        Returns:
            script (str): The script of the video.
        """
        if get_script_format() == "tip":
            return self._generate_tip_script()

        sentence_length = get_script_sentence_length()

        extra = get_script_instructions()
        if self.facts:
            extra += "\n        " + self._facts_block().replace("\n", "\n        ")

        prompt = f"""
        Generate a script for a video in {sentence_length} sentences, depending on the subject of the video.

        The script is to be returned as a string with the specified number of paragraphs.

        Here is an example of a string:
        "This is an example string."

        Do not under any circumstance reference this prompt in your response.

        Get straight to the point, don't start with unnecessary things like, "welcome to this video".

        Obviously, the script should be related to the subject of the video.
        
        YOU MUST NOT EXCEED THE {sentence_length} SENTENCES LIMIT. MAKE SURE THE {sentence_length} SENTENCES ARE SHORT.
        YOU MUST NOT INCLUDE ANY TYPE OF MARKDOWN OR FORMATTING IN THE SCRIPT, NEVER USE A TITLE.
        YOU MUST WRITE THE SCRIPT IN THE LANGUAGE SPECIFIED IN [LANGUAGE].
        ONLY RETURN THE RAW CONTENT OF THE SCRIPT. DO NOT INCLUDE "VOICEOVER", "NARRATOR" OR SIMILAR INDICATORS OF WHAT SHOULD BE SPOKEN AT THE BEGINNING OF EACH PARAGRAPH OR LINE. YOU MUST NOT MENTION THE PROMPT, OR ANYTHING ABOUT THE SCRIPT ITSELF. ALSO, NEVER TALK ABOUT THE AMOUNT OF PARAGRAPHS OR LINES. JUST WRITE THE SCRIPT
        {extra}

        Subject: {self.subject}
        Language: {self.language}
        """
        completion = self.generate_response(prompt)

        # Apply regex to remove *
        completion = re.sub(r"\*", "", completion)

        if not completion:
            error("The generated script is empty.")
            return

        if len(completion) > 5000:
            if get_verbose():
                warning("Generated Script is too long. Retrying...")
            return self.generate_script()

        outro = get_script_outro()
        if outro and outro.lower().rstrip(".!") not in completion.lower():
            completion = completion.rstrip() + " " + outro

        self.script = completion

        return completion

    def _word_range(self) -> tuple:
        """Target word count from min/max_video_duration (about 2.5 spoken words per second)."""
        min_dur, max_dur = get_video_duration_range()
        low = round((min_dur or 25) * 2.5)
        high = round((max_dur or 45) * 2.5) - 8
        return low, max(high, low + 10)

    @staticmethod
    def _drop_repeated_sentences(script: str) -> str:
        """
        Removes sentences that repeat an earlier one, word for word or in
        other words (models pad short news this way).
        """
        from difflib import SequenceMatcher

        kept, seen = [], []
        for sentence in re.split(r"(?<=[.!?])\s+", script):
            words = re.sub(r"[^a-z0-9 ]", "", sentence.lower()).split()
            if words and any(SequenceMatcher(None, words, w).ratio() >= 0.6 for w in seen):
                continue
            seen.append(words)
            kept.append(sentence)
        return " ".join(kept)

    _MODEL_VERSION = re.compile(
        r"\b(Gemini|GPT|ChatGPT|Claude|Llama|Grok|Mistral|DeepSeek|Qwen|Sonnet|Opus|Haiku|Nano Banana)"
        r"[\s-]?(\d+(?:\.\d+)?[a-z]?)\b"
    )

    def _drop_unsourced_versions(self, script: str) -> str:
        """
        Removes model version numbers ("Gemini 1.5", "GPT-4o") that neither the
        topic nor the news facts mention. The LLM's knowledge of versions is
        out of date, and prompt rules alone do not stop it naming old ones.
        """
        source = (str(self.subject) + " " + " ".join(self.facts or [])).lower()

        def fix(match):
            if match.group(0).lower() in source:
                return match.group(0)
            warning(f'Removed unsourced model version "{match.group(0)}" from the script.')
            return match.group(1)

        return self._MODEL_VERSION.sub(fix, script)

    def _is_news(self) -> bool:
        return bool(self.facts) and self.facts_kind == "news"

    def _facts_block(self) -> str:
        if not self.facts:
            return ""
        kind = "This is a news story." if self._is_news() else "These facts are checked and current."
        return (f"{kind} Use ONLY these facts for model names, versions, features, prices, "
                "plans and dates; do not invent any others:\n- " + "\n- ".join(self.facts))

    def _generate_tip_script(self) -> str:
        """
        Writes a script in the "tip" format: a hook, one specific thing the
        viewer can copy (prompt, command, setting, feature), a concrete
        example and a payoff. A second pass acts as a strict technical editor
        that fixes factual errors and vague wording.

        Returns:
            script (str): The script of the video.
        """
        low, high = self._word_range()
        if self._is_news():
            # A news story has only a few facts; a long target makes the model
            # repeat them to fill the length.
            low, high = 35, min(high, 75)
        outro = get_script_outro()
        audience = get_script_instructions() or "students and developers who use AI tools for coding, studying and work"

        if self.facts and not self._is_news():
            # A guide with checked facts (e.g. comparing new models): the model
            # must not fill in details from its out-of-date knowledge.
            structure = f"""Structure:
1. Hook, the first sentence, max 12 words: a specific promise, like which model
   to pick for which job. Never start with "Did you know", "Imagine" or "What is".
2. The facts above, most useful first: for each model or tool, what it is best
   for in daily work and who can get it, in plain words.
3. One clear rule of thumb the viewer can act on, based only on the facts.
4. End with exactly: "{outro}"
Every claim about a model, product, plan or price must come from the facts above.
Do not rank models by quality unless the facts do."""
        elif self.facts:
            # News: there is often no prompt or command to copy, and asking for
            # an example and a payoff makes the model invent them.
            structure = f"""Structure:
1. Hook, the first sentence, max 12 words: the most useful fact for developers,
   stated plainly. Never start with "Did you know", "Imagine" or "Breaking".
2. What changed: the facts above, in plain words, most useful first.
3. Who it is for: who can use it and how to get it, only if the facts say so.
4. End with exactly: "{outro}"
Every sentence must come from the facts above. No examples, use cases, numbers
or benefits that the facts do not state."""
        else:
            structure = f"""Structure:
1. Hook, the first sentence, max 12 words: a specific promise, a surprising result,
   or a common mistake the viewer is making. Never start with "Did you know",
   "Have you ever", "Imagine", "In today's world" or "What is".
2. The one thing: name the exact prompt, command, setting, shortcut or feature,
   word for word, so the viewer can copy it.
3. Show it: one concrete example with real details, for example the actual
   prompt and what comes back, or the command and what it does.
4. Payoff: one sentence on what it saves or changes.
5. End with exactly: "{outro}"
"""

        prompt = f"""
You write voiceovers for "{self._account_nickname}", a YouTube Shorts channel about {self.niche}.
Audience: {audience}
Topic: {self.subject}
{self._facts_block()}

Write a voiceover of {low} to {high} words.

{structure}
Rules:
- One idea only, explained specifically. Avoid vague words like "unlock",
  "game changer", "master", "boost productivity", "revolutionize".
- Every statement must be correct. If you are not sure about a detail
  (version, price, limit, release date), leave it out. Never invent features.
- Do not define basic terms like artificial intelligence.
- Today is {datetime.now():%B %Y}. Your knowledge of AI model versions is out of
  date: never name a model version or number (like "Gemini 1.5" or "GPT-4o")
  unless the topic or facts above name it. Say "the latest Gemini model" instead.
- Never repeat a sentence or a fact.
- Speak to one viewer as "you". Short spoken sentences.
- No emoji, hashtags, markdown, lists, headings or stage directions.
- Language: {self.language}

Return only the voiceover text.
"""
        draft = generate_script_text(prompt)

        news_rule = ("5. Delete every claim, number, example or benefit about a model or product "
                     "that is not stated in the facts above, even if that makes it shorter than asked.\n"
                     if self.facts else "")
        review = f"""
You are a strict senior software engineer and editor. Check this YouTube Shorts
voiceover for {audience}.
Topic: {self.subject}
{self._facts_block()}

Voiceover:
{draft}

Fix it:
1. Correct every factual error (wrong definitions, wrong product names or
   features, invented numbers). Remove any claim you cannot verify.
2. The first sentence must be a strong, specific hook (not "Did you know").
3. Keep the exact prompt, command or example; make vague sentences specific.
4. Keep it between {low} and {high} words, as plain spoken text, ending with "{outro}".
{news_rule}
Return only the corrected voiceover text, nothing else.
"""
        script = generate_script_text(review) or draft
        script = re.sub(r"[*#_`]", "", str(script)).strip().strip('"').strip()
        script = self._drop_repeated_sentences(script)
        script = self._drop_unsourced_versions(script)
        if outro and outro.lower().rstrip(".!") not in script.lower():
            script = script.rstrip() + " " + outro

        if not script:
            error("The generated script is empty.")
            return
        self.script = script
        info(f" => Script ({len(script.split())} words): {script}")
        return script

    def generate_metadata(self) -> dict:
        """
        Generates Video metadata for the to-be-uploaded YouTube Short (Title, Description).

        Returns:
            metadata (dict): The generated metadata.
        """
        if get_script_format() == "tip":
            title = generate_script_text(
                "Write a YouTube Shorts title for this video.\n"
                f"Script: {self.script}\n\n"
                "Rules: at most 55 characters before the hashtags; tell the viewer exactly "
                "what they get (e.g. 'The ChatGPT prompt that reviews your code'); specific "
                "and curiosity-driven but honest; no emoji, no ALL CAPS words, no quotes. "
                "End with 2 relevant hashtags. Return only the title."
            )
        else:
            title = self.generate_response(
                f"Please generate a YouTube Video Title for the following subject, including hashtags: {self.subject}. Only return the title, nothing else. Limit the title under 100 characters."
            )

        title = title.strip().strip('"').strip("'").strip()
        # Fix product-name casing in the title text (hashtags stay as they are).
        names = {"ai": "AI", "sql": "SQL", "api": "API", "gemini": "Gemini", "chatgpt": "ChatGPT",
                 "claude": "Claude", "python": "Python", "github": "GitHub", "copilot": "Copilot",
                 "javascript": "JavaScript", "regex": "regex", "perplexity": "Perplexity",
                 "gpt": "GPT", "openai": "OpenAI", "codex": "Codex", "astra": "Astra", "sol": "Sol",
                 "carbon": "Carbon", "neon": "Neon", "hydrogen": "Hydrogen", "fable": "Fable",
                 "opus": "Opus", "sonnet": "Sonnet", "haiku": "Haiku", "anthropic": "Anthropic"}
        title = re.sub(
            r"(?<![#\w])([A-Za-z]+)\b",
            lambda m: names.get(m.group(1).lower(), m.group(1)),
            title,
        )

        if len(title) > 100:
            if get_verbose():
                warning("Generated Title is too long. Retrying...")
            return self.generate_metadata()

        if get_script_format() == "tip":
            description = generate_script_text(
                "Write a YouTube Shorts description for this script.\n"
                f"Script: {self.script}\n\n"
                "Two short sentences on what the viewer learns. If the script contains an "
                "exact prompt or command, add it on its own line after 'Try it:'. Then one "
                "line with 3 to 5 relevant hashtags. No emoji, no markdown. Return only the description."
            )
        else:
            description = self.generate_response(
                f"Please generate a YouTube Video Description for the following script: {self.script}. Only return the description, nothing else."
            )

        description = description.strip().strip('"').strip()
        title = self._drop_unsourced_versions(title)
        description = self._drop_unsourced_versions(description)

        self.metadata = {"title": title, "description": description}

        return self.metadata

    def generate_prompts(self) -> List[str]:
        """
        Generates AI Image Prompts based on the provided Video Script.

        Returns:
            image_prompts (List[str]): Generated List of image prompts.
        """
        # One image every ~3 seconds of voiceover (6-15 images). The original
        # len(script) / 3 counted characters, asking for 100+ images.
        tts_path = getattr(self, "tts_path", None)
        if tts_path and os.path.exists(tts_path):
            clip = AudioFileClip(tts_path)
            n_prompts = int(min(15, max(6, round(clip.duration / 3))))
            clip.close()
        else:
            n_prompts = int(min(15, max(6, len(re.findall(r"[.!?]", self.script)) * 2)))

        if get_image_provider() == "pixabay":
            # Stock photo search works best with short keyword queries,
            # not long descriptive AI image prompts.
            prompt = f"""
        Generate {n_prompts} stock photo search queries for a short video.
        Subject: {self.subject}

        Each query must be 2 to 4 plain English words describing a concrete,
        photographable scene or object that a stock photo site would have.
        Show people, devices and places, e.g. "student using laptop",
        "code on monitor", "smartphone in hand", "robot hand", "data center
        servers", "team meeting office". Never use abstract words such as
        AI, intelligence, prediction, analysis, experience, concept or
        technology on their own. Do not use names, quotes or punctuation.
        The channel niche is: {self.niche}. Every query must fit that niche.

        The queries are to be returned as a JSON-Array of strings.

        YOU MUST ONLY RETURN THE JSON-ARRAY OF STRINGS.
        YOU MUST NOT RETURN ANYTHING ELSE.

        Here is an example of a JSON-Array of strings:
        ["query one", "query two", "query three"]

        For context, here is the full text:
        {self.script}
        """
        else:
            prompt = f"""
        Generate {n_prompts} Image Prompts for AI Image Generation,
        depending on the subject of a video.
        Subject: {self.subject}

        The image prompts are to be returned as
        a JSON-Array of strings.

        Each search term should consist of a full sentence,
        always add the main subject of the video.

        Be emotional and use interesting adjectives to make the
        Image Prompt as detailed as possible.

        YOU MUST ONLY RETURN THE JSON-ARRAY OF STRINGS.
        YOU MUST NOT RETURN ANYTHING ELSE.
        YOU MUST NOT RETURN THE SCRIPT.

        The search terms must be related to the subject of the video.
        Here is an example of a JSON-Array of strings:
        ["image prompt 1", "image prompt 2", "image prompt 3"]

        For context, here is the full text:
        {self.script}
        """

        completion = (
            str(self.generate_response(prompt))
            .replace("```json", "")
            .replace("```", "")
        )

        image_prompts = []

        if "image_prompts" in completion:
            image_prompts = json.loads(completion)["image_prompts"]
        else:
            try:
                image_prompts = json.loads(completion)
                if get_verbose():
                    info(f" => Generated Image Prompts: {image_prompts}")
            except Exception:
                if get_verbose():
                    warning(
                        "LLM returned an unformatted response. Attempting to clean..."
                    )

                # Get everything between [ and ], and turn it into a list
                r = re.compile(r"\[.*\]")
                image_prompts = r.findall(completion)
                if len(image_prompts) == 0:
                    if get_verbose():
                        warning("Failed to generate Image Prompts. Retrying...")
                    return self.generate_prompts()

        if len(image_prompts) > n_prompts:
            image_prompts = image_prompts[: int(n_prompts)]

        self.image_prompts = image_prompts

        success(f"Generated {len(image_prompts)} Image Prompts.")

        return image_prompts

    def _persist_image(self, image_bytes: bytes, provider_label: str) -> str:
        """
        Writes generated image bytes to a PNG file in .mp.

        Args:
            image_bytes (bytes): Image payload
            provider_label (str): Label for logging

        Returns:
            path (str): Absolute image path
        """
        image_path = os.path.join(ROOT_DIR, ".mp", str(uuid4()) + ".png")

        with open(image_path, "wb") as image_file:
            image_file.write(image_bytes)

        if get_verbose():
            info(f' => Wrote image from {provider_label} to "{image_path}"')

        self.images.append(image_path)
        return image_path

    def generate_image_nanobanana2(self, prompt: str) -> str:
        """
        Generates an AI Image using Nano Banana 2 API (Gemini image API).

        Args:
            prompt (str): Prompt for image generation

        Returns:
            path (str): The path to the generated image.
        """
        print(f"Generating Image using Nano Banana 2 API: {prompt}")

        api_key = get_nanobanana2_api_key()
        if not api_key:
            error("nanobanana2_api_key is not configured.")
            return None

        base_url = get_nanobanana2_api_base_url().rstrip("/")
        model = get_nanobanana2_model()
        aspect_ratio = get_nanobanana2_aspect_ratio()

        endpoint = f"{base_url}/models/{model}:generateContent"
        payload = {
            "contents": [{"parts": [{"text": prompt}]}],
            "generationConfig": {
                "responseModalities": ["IMAGE"],
                "imageConfig": {"aspectRatio": aspect_ratio},
            },
        }

        try:
            response = requests.post(
                endpoint,
                headers={"x-goog-api-key": api_key, "Content-Type": "application/json"},
                json=payload,
                timeout=300,
            )
            response.raise_for_status()
            body = response.json()

            candidates = body.get("candidates", [])
            for candidate in candidates:
                content = candidate.get("content", {})
                for part in content.get("parts", []):
                    inline_data = part.get("inlineData") or part.get("inline_data")
                    if not inline_data:
                        continue
                    data = inline_data.get("data")
                    mime_type = inline_data.get("mimeType") or inline_data.get("mime_type", "")
                    if data and str(mime_type).startswith("image/"):
                        image_bytes = base64.b64decode(data)
                        return self._persist_image(image_bytes, "Nano Banana 2 API")

            if get_verbose():
                warning(f"Nano Banana 2 did not return an image payload. Response: {body}")
            return None
        except Exception as e:
            if get_verbose():
                warning(f"Failed to generate image with Nano Banana 2 API: {str(e)}")
            return None

    def _pixabay_queries(self, prompt: str) -> List[str]:
        """
        Builds Pixabay search queries from a prompt, from most to least specific.
        Pixabay matches all words, so long prompts are reduced to keywords.

        Args:
            prompt (str): Search term or image prompt

        Returns:
            queries (List[str]): Distinct queries to try in order
        """
        stopwords = {
            "a", "an", "the", "and", "or", "of", "in", "on", "at", "to", "for",
            "with", "by", "from", "into", "over", "under", "is", "are", "was",
            "be", "its", "it", "this", "that", "their", "his", "her", "as",
            "while", "very", "showing", "depicting", "image", "photo", "picture",
        }
        words = [
            w for w in re.sub(r"[^a-zA-Z0-9 ]", " ", prompt).lower().split()
            if w not in stopwords and len(w) > 1
        ]

        # Fall back to generic, on-niche technology searches instead of
        # single words, which return random photos.
        candidates = [
            " ".join(words[:4]),
            " ".join(words[:3]),
            " ".join(words[:2]),
            "person using laptop",
            "computer code screen",
            "artificial intelligence robot",
        ]

        queries = []
        for query in candidates:
            query = query.strip()[:100]
            if query and query not in queries:
                queries.append(query)
        return queries

    def _pixabay_get(self, url: str, params: dict | None = None, timeout: int = 30):
        """
        GET for Pixabay that waits and retries when rate limited (HTTP 429),
        so a busy moment does not replace the photo with a generic fallback.
        """
        for attempt in range(4):
            response = requests.get(url, params=params, timeout=timeout)
            if response.status_code != 429:
                response.raise_for_status()
                time.sleep(0.4)
                return response
            wait = int(response.headers.get("Retry-After") or 0) or 3 * (attempt + 1)
            if get_verbose():
                warning(f"Pixabay is rate limiting, waiting {wait}s...")
            time.sleep(min(wait, 30))
        response.raise_for_status()
        return response

    def generate_image_pixabay(self, prompt: str) -> str:
        """
        Downloads a vertical stock photo from Pixabay matching the prompt.

        Args:
            prompt (str): Search term for the image

        Returns:
            path (str): The path to the downloaded image.
        """
        api_key = get_pixabay_api_key()
        if not api_key:
            error("pixabay_api_key is not configured.")
            return None

        for query in self._pixabay_queries(prompt):
            print(f"Searching Pixabay for: {query}")
            try:
                response = self._pixabay_get(
                    "https://pixabay.com/api/",
                    params={
                        "key": api_key,
                        "q": query,
                        "image_type": "photo",
                        "orientation": "vertical",
                        "safesearch": "true",
                        "per_page": 30,
                    },
                    timeout=30,
                )
                response.raise_for_status()
                hits = [
                    hit for hit in response.json().get("hits", [])
                    if hit.get("id") not in self._used_pixabay_ids
                    and hit.get("largeImageURL")
                    and not (
                        {t.strip().lower() for t in str(hit.get("tags", "")).split(",")}
                        & PIXABAY_BLOCKED_TAGS
                    )
                ]
                if not hits:
                    continue

                # Pick among the top results so repeated queries vary.
                hit = random.choice(hits[:5])
                image = self._pixabay_get(hit["largeImageURL"], timeout=60)

                self._used_pixabay_ids.add(hit["id"])
                return self._persist_image(image.content, "Pixabay")
            except Exception as e:
                if get_verbose():
                    # requests puts the full URL (including the API key) in errors
                    message = str(e).replace(api_key, "***")
                    warning(f"Pixabay request failed for '{query}': {message}")

        warning(f"No Pixabay image found for: {prompt}")
        return None

    def generate_image(self, prompt: str) -> str:
        """
        Gets an image for the prompt from the configured image provider.

        Args:
            prompt (str): Reference for image generation

        Returns:
            path (str): The path to the generated image.
        """
        provider = get_image_provider()
        if provider == "pixabay":
            return self.generate_image_pixabay(prompt)
        if provider != "nanobanana2":
            warning(f"Unknown image_provider '{provider}', using nanobanana2.")
        return self.generate_image_nanobanana2(prompt)

    def generate_script_to_speech(self, tts_instance: TTS) -> str:
        """
        Converts the generated script into Speech using KittenTTS and returns the path to the wav file.

        Args:
            tts_instance (tts): Instance of TTS Class.

        Returns:
            path_to_wav (str): Path to generated audio (WAV Format).
        """
        path = os.path.join(ROOT_DIR, ".mp", str(uuid4()) + ".wav")

        # Clean script, remove every character that is not a word character, a space, a period, a question mark, or an exclamation mark.
        if get_tts_engine() == "kokoro":
            # Kokoro uses commas, colons and apostrophes for natural pauses
            # and contractions ("don't"), so only drop symbols it would read out.
            self.script = re.sub(r"[^\w\s.?!,:;'\u2019-]", "", self.script)
        else:
            self.script = re.sub(r"[^\w\s.?!]", "", self.script)

        tts_instance.synthesize(self.script, path)

        self.tts_path = path

        if get_verbose():
            info(f' => Wrote TTS to "{path}"')

        return path

    def add_video(self, video: dict) -> None:
        """
        Adds a video to the cache.

        Args:
            video (dict): The video to add

        Returns:
            None
        """
        videos = self.get_videos()
        videos.append(video)

        cache = get_youtube_cache_path()

        with open(cache, "r") as file:
            previous_json = json.loads(file.read())

            # Find our account
            accounts = previous_json["accounts"]
            for account in accounts:
                if account["id"] == self._account_uuid:
                    account["videos"].append(video)

            # Commit changes
            with open(cache, "w") as f:
                f.write(json.dumps(previous_json))

    def generate_subtitles(self, audio_path: str) -> str:
        """
        Generates subtitles for the audio using the configured STT provider.

        Args:
            audio_path (str): The path to the audio file.

        Returns:
            path (str): The path to the generated SRT File.
        """
        provider = str(get_stt_provider() or "local_whisper").lower()

        if provider == "local_whisper":
            return self.generate_subtitles_local_whisper(audio_path)

        if provider == "third_party_assemblyai":
            return self.generate_subtitles_assemblyai(audio_path)

        warning(f"Unknown stt_provider '{provider}'. Falling back to local_whisper.")
        return self.generate_subtitles_local_whisper(audio_path)

    def generate_subtitles_assemblyai(self, audio_path: str) -> str:
        """
        Generates subtitles using AssemblyAI.

        Args:
            audio_path (str): Audio file path

        Returns:
            path (str): Path to SRT file
        """
        aai.settings.api_key = get_assemblyai_api_key()
        config = aai.TranscriptionConfig()
        transcriber = aai.Transcriber(config=config)
        transcript = transcriber.transcribe(audio_path)
        subtitles = transcript.export_subtitles_srt()

        srt_path = os.path.join(ROOT_DIR, ".mp", str(uuid4()) + ".srt")

        with open(srt_path, "w") as file:
            file.write(subtitles)

        return srt_path

    def _format_srt_timestamp(self, seconds: float) -> str:
        """
        Formats a timestamp in seconds to SRT format.

        Args:
            seconds (float): Seconds

        Returns:
            ts (str): HH:MM:SS,mmm
        """
        total_millis = max(0, int(round(seconds * 1000)))
        hours = total_millis // 3600000
        minutes = (total_millis % 3600000) // 60000
        secs = (total_millis % 60000) // 1000
        millis = total_millis % 1000
        return f"{hours:02d}:{minutes:02d}:{secs:02d},{millis:03d}"

    def generate_subtitles_local_whisper(self, audio_path: str) -> str:
        """
        Generates subtitles using local Whisper (faster-whisper).

        Args:
            audio_path (str): Audio file path

        Returns:
            path (str): Path to SRT file
        """
        try:
            from faster_whisper import WhisperModel
        except ImportError:
            error(
                "Local STT selected but 'faster-whisper' is not installed. "
                "Install it or switch stt_provider to third_party_assemblyai."
            )
            raise

        model = WhisperModel(
            get_whisper_model(),
            device=get_whisper_device(),
            compute_type=get_whisper_compute_type(),
        )
        segments, _ = model.transcribe(audio_path, vad_filter=True)

        lines = []
        for idx, segment in enumerate(segments, start=1):
            start = self._format_srt_timestamp(segment.start)
            end = self._format_srt_timestamp(segment.end)
            text = str(segment.text).strip()

            if not text:
                continue

            lines.append(str(idx))
            lines.append(f"{start} --> {end}")
            lines.append(text)
            lines.append("")

        subtitles = "\n".join(lines)
        srt_path = os.path.join(ROOT_DIR, ".mp", str(uuid4()) + ".srt")
        with open(srt_path, "w", encoding="utf-8") as file:
            file.write(subtitles)

        return srt_path

    def combine(self) -> str:
        """
        Combines everything into the final video.

        Returns:
            path (str): The path to the generated MP4 File.
        """
        combined_image_path = os.path.join(ROOT_DIR, ".mp", str(uuid4()) + ".mp4")
        threads = get_threads()
        tts_clip = AudioFileClip(self.tts_path)
        max_duration = tts_clip.duration
        req_dur = max_duration / len(self.images)

        durations = getattr(self, "scene_durations", None)
        cards = bool(durations) and len(durations) == len(self.images)

        # Make a generator that returns a caption clip when called with consecutive
        if cards:
            # Smaller captions in the band below the cards.
            generator = lambda txt: captions.text_clip(
                txt,
                os.path.join(get_fonts_dir(), get_font()),
                fontsize=72,
                color="#FFE14D",
                stroke_color="black",
                stroke_width=4,
                size=(920, 250),
            )
        else:
            generator = lambda txt: captions.text_clip(
                txt,
                os.path.join(get_fonts_dir(), get_font()),
                fontsize=100,
                color="#FFFF00",
                stroke_color="black",
                stroke_width=5,
                size=(1080, 1920),
            )

        print(colored("[+] Combining images...", "blue"))

        clips = []
        tot_dur = 0
        if cards:
            scale = max_duration / sum(durations)
            for image_path, duration in zip(self.images, durations):
                clips.append(self._zoom_clip(image_path, duration * scale))
            tot_dur = max_duration

        # Add downloaded clips over and over until the duration of the audio (max_duration) has been reached
        while tot_dur < max_duration:
            for image_path in self.images:
                # Load as plain RGB: mixing RGBA and RGB images makes MoviePy 1.0.3
                # give RGB clips a 1x1 mask, which blacks out the video once
                # subtitles are composited on top.
                clip = ImageClip(np.array(Image.open(image_path).convert("RGB")))
                clip.duration = req_dur
                clip = clip.set_fps(30)

                # Not all images are same size,
                # so we need to resize them
                if round((clip.w / clip.h), 4) < 0.5625:
                    if get_verbose():
                        info(f" => Resizing Image: {image_path} to 1080x1920")
                    clip = crop(
                        clip,
                        width=clip.w,
                        height=round(clip.w / 0.5625),
                        x_center=clip.w / 2,
                        y_center=clip.h / 2,
                    )
                else:
                    if get_verbose():
                        info(f" => Resizing Image: {image_path} to 1920x1080")
                    clip = crop(
                        clip,
                        width=round(0.5625 * clip.h),
                        height=clip.h,
                        x_center=clip.w / 2,
                        y_center=clip.h / 2,
                    )
                clip = clip.resize((1080, 1920))

                # FX (Fade In)
                # clip = clip.fadein(2)

                clips.append(clip)
                tot_dur += clip.duration

        final_clip = concatenate_videoclips(clips)
        final_clip = final_clip.set_fps(30)
        try:
            random_song = choose_random_song()
        except Exception:
            random_song = None
            warning("No background music found in Songs/, continuing with voiceover only.")

        # Subtitle layers to put over the video: animated word captions, or
        # the original line-by-line SubtitlesClip.
        subtitle_layers = self._word_captions(cards)
        if not subtitle_layers:
            try:
                subtitles_path = self.generate_subtitles(self.tts_path)
                equalize_subtitles(subtitles_path, 22 if cards else 10)
                subtitles = SubtitlesClip(subtitles_path, generator)
                subtitles = subtitles.set_pos(("center", 1290) if cards else ("center", "center"))
                subtitle_layers = [subtitles]
            except Exception as e:
                warning(f"Failed to generate subtitles, continuing without subtitles: {e}")

        audio_tracks = [tts_clip.set_fps(44100)]
        if random_song:
            random_song_clip = AudioFileClip(random_song).set_fps(44100)

            # Turn down volume
            random_song_clip = random_song_clip.fx(afx.volumex, 0.1)
            audio_tracks.append(random_song_clip)
        comp_audio = CompositeAudioClip(audio_tracks)

        final_clip = final_clip.set_audio(comp_audio)
        final_clip = final_clip.set_duration(tts_clip.duration)

        if subtitle_layers:
            # Subtitle timings can run slightly past the voiceover; cap the
            # length so the video does not end on black frames.
            final_clip = CompositeVideoClip([final_clip] + subtitle_layers).set_duration(
                tts_clip.duration
            )

        final_clip.write_videofile(combined_image_path, threads=threads)

        success(f'Wrote Video to "{combined_image_path}"')

        return combined_image_path

    def _word_captions(self, cards: bool) -> list:
        """
        Builds animated captions a few words at a time, spelled as in the
        script (caption_style = "words"). Returns [] to use line subtitles.
        """
        if get_caption_style() != "words":
            return []
        if str(get_stt_provider() or "local_whisper").lower() != "local_whisper":
            warning('caption_style "words" needs stt_provider local_whisper; using line subtitles.')
            return []
        try:
            heard = captions.whisper_words(
                self.tts_path,
                get_whisper_model(),
                get_whisper_device(),
                get_whisper_compute_type(),
            )
            timed = captions.align_to_script(self.script, heard)
            chunks = captions.chunk(timed)
            if not chunks:
                return []
            if get_verbose():
                info(f" => {len(chunks)} word captions")
            make_text = lambda txt: captions.text_clip(
                txt,
                os.path.join(get_fonts_dir(), get_font()),
                fontsize=88 if cards else 100,
                color="#FFE14D",
                stroke_color="black",
                stroke_width=5,
                size=(920, 250),
            )
            return captions.caption_clips(
                chunks, make_text, ("center", 1290) if cards else ("center", "center")
            )
        except Exception as e:
            warning(f"Word captions failed, using line subtitles: {e}")
            return []

    def _zoom_clip(self, image_path: str, duration: float, zoom: float = 0.05):
        """
        A 1080x1920 clip of a still image that slowly zooms in, so scenes
        are not completely static.
        """
        base = Image.open(image_path).convert("RGB")
        if base.size != (1080, 1920):
            base = scene_cards._cover(base, 1080, 1920)
        width, height = base.size

        def make_frame(t):
            factor = 1 + zoom * min(t / max(duration, 0.01), 1)
            w, h = width / factor, height / factor
            left, top = (width - w) / 2, (height - h) / 2
            return np.array(base.resize((width, height), Image.BILINEAR, box=(left, top, left + w, top + h)))

        return VideoClip(make_frame, duration=duration).set_fps(30)

    def generate_scenes(self, screenshot_path: str | None = None) -> List[str]:
        """
        Builds the visuals as explainer cards: one scene per script sentence,
        planned by the LLM, rendered over a blurred stock photo, and timed to
        the sentence in the voiceover.

        Args:
            screenshot_path (str | None): Page screenshot shown in the first scene

        Returns:
            images (List[str]): Rendered scene images, in order
        """
        sentences = scene_cards.split_sentences(self.script)
        planned = scene_cards.plan_scenes(sentences, self.subject, self.niche, self.generate_response)
        layouts = ", ".join(scene["layout"] for scene in planned)
        info(f" => Planned {len(planned)} scenes: {layouts}")

        use_photos = bool(get_pixabay_api_key())
        rendered = []
        for index, scene in enumerate(planned):
            photo = None
            if use_photos and scene.get("photo"):
                photo = self.generate_image_pixabay(str(scene["photo"]))
            out_path = os.path.join(ROOT_DIR, ".mp", str(uuid4()) + ".png")
            scene_cards.render_scene(
                scene,
                out_path,
                photo_path=photo,
                screenshot_path=screenshot_path if index == 0 else None,
                brand=self._account_nickname,
                index=index,
                total=len(planned),
            )
            rendered.append(out_path)

        self.scenes = planned
        self.images = rendered
        audio = AudioFileClip(self.tts_path)
        self.scene_durations = scene_cards.scene_durations(sentences, audio.duration)
        audio.close()
        success(f"Rendered {len(rendered)} scenes.")
        return rendered

    def set_topic(self, topic: str) -> str:
        """
        Sets a user-provided topic for the next video instead of generating one.

        Args:
            topic (str): The topic / video idea supplied by the user.

        Returns:
            topic (str): The cleaned topic that was stored.

        Raises:
            ValueError: If the topic is empty or whitespace only.
        """
        cleaned = " ".join(str(topic).split())

        if not cleaned:
            raise ValueError("Topic cannot be empty.")

        self.subject = cleaned

        return cleaned

    def generate_script_within_duration(self, tts_instance: TTS, max_attempts: int = 5) -> str:
        """
        Generates the script and its voiceover. If min/max_video_duration are
        configured, regenerates the script until the voiceover length fits,
        keeping the closest attempt if none fits.

        Args:
            tts_instance (TTS): Instance of TTS Class.
            max_attempts (int): Maximum number of scripts to try.

        Returns:
            path (str): Path to the chosen voiceover WAV file.
        """
        min_dur, max_dur = get_video_duration_range()
        if self._is_news() and min_dur:
            # A short true news Short beats one padded with invented details.
            min_dur = min(min_dur, 15)
        best = None  # (distance, script, tts_path, duration)

        for attempt in range(1, max_attempts + 1):
            self.generate_script()
            self.generate_script_to_speech(tts_instance)

            if not min_dur and not max_dur:
                return self.tts_path

            clip = AudioFileClip(self.tts_path)
            duration = clip.duration
            clip.close()

            distance = 0.0
            if min_dur and duration < min_dur:
                distance = min_dur - duration
            elif max_dur and duration > max_dur:
                distance = duration - max_dur

            info(f" => Voiceover attempt {attempt}: {duration:.1f}s (target {min_dur:g}-{max_dur:g}s)")

            if best is None or distance < best[0]:
                if best is not None and os.path.exists(best[2]):
                    os.remove(best[2])
                best = (distance, self.script, self.tts_path, duration)
            elif os.path.exists(self.tts_path):
                os.remove(self.tts_path)

            if distance == 0:
                break

        _, self.script, self.tts_path, duration = best
        if best[0] > 0:
            warning(f"No script fit the duration range after {max_attempts} attempts, using the closest ({duration:.1f}s).")
        else:
            success(f" => Voiceover length {duration:.1f}s is within range.")
        return self.tts_path

    def capture_screenshot(self, url: str) -> str:
        """
        Takes a vertical screenshot of a web page for use in the video.
        Uses a fresh, empty Firefox profile so no logged-in account or
        private data can appear in the screenshot.

        Args:
            url (str): Page to capture

        Returns:
            path (str | None): Path to the PNG, or None on failure.
        """
        profile_dir = os.path.join(
            os.path.dirname(os.path.abspath(self._fp_profile_path)), "mpv2-screenshot"
        )
        browser = None
        try:
            shutil.rmtree(profile_dir, ignore_errors=True)
            os.makedirs(profile_dir)

            options = Options()
            options.add_argument("--headless")
            options.add_argument("-profile")
            options.add_argument(profile_dir)

            browser = webdriver.Firefox(
                service=Service(GeckoDriverManager().install()), options=options
            )
            browser.set_window_size(1080, 1920)
            browser.get(url)
            time.sleep(8)

            path = os.path.join(ROOT_DIR, ".mp", str(uuid4()) + ".png")
            browser.save_screenshot(path)
            success(f" => Captured screenshot of {url}")
            return path
        except Exception as e:
            warning(f"Could not capture screenshot of {url}: {e}")
            return None
        finally:
            if browser is not None:
                browser.quit()
            shutil.rmtree(profile_dir, ignore_errors=True)

    def generate_video(
        self,
        tts_instance: TTS,
        topic: str | None = None,
        screenshot_url: str | None = None,
        facts: List[str] | None = None,
        facts_kind: str | None = None,
    ) -> str:
        """
        Generates a YouTube Short based on the provided niche and language.

        Args:
            tts_instance (TTS): Instance of TTS Class.
            topic (str | None): Optional user-provided topic. When given, the
                LLM topic generation step is skipped and this topic is used
                as the subject of the video instead.
            screenshot_url (str | None): Optional page whose screenshot is
                shown as the first image of the video.
            facts (List[str] | None): Optional facts the script must stick to.
            facts_kind (str | None): "news" (a news story, short facts-only
                script) or "guide" (facts written in topics.txt). Default "news".

        Returns:
            path (str): The path to the generated MP4 File.
        """
        # Use the custom topic if one was supplied, otherwise generate one
        if topic is not None and topic.strip():
            self.set_topic(topic)

            if get_verbose():
                info(f" => Using custom topic: {self.subject}")
        else:
            self.generate_topic()

        self.facts = list(facts or [])
        self.facts_kind = facts_kind or "news"

        # Generate the Script and its voiceover, retrying until the
        # voiceover fits the configured duration range
        self.generate_script_within_duration(tts_instance)

        # Generate the Metadata
        self.generate_metadata()

        if get_visual_style() == "cards":
            # One explainer card per sentence, with the page screenshot
            # framed in the first scene
            screenshot = self.capture_screenshot(screenshot_url) if screenshot_url else None
            self.generate_scenes(screenshot_path=screenshot)
        else:
            # Generate the Image Prompts
            self.generate_prompts()

            # Generate the Images
            for prompt in self.image_prompts:
                self.generate_image(prompt)

            # Show a screenshot of the source / tool page first
            if screenshot_url:
                screenshot = self.capture_screenshot(screenshot_url)
                if screenshot:
                    self.images.insert(0, screenshot)

        # Combine everything
        path = self.combine()

        if get_verbose():
            info(f" => Generated Video: {path}")

        self.video_path = os.path.abspath(path)

        return path

    def get_channel_id(self) -> str:
        """
        Gets the Channel ID of the YouTube Account.

        Returns:
            channel_id (str): The Channel ID.
        """
        driver = self.browser
        driver.get("https://studio.youtube.com")
        time.sleep(2)
        channel_id = driver.current_url.split("/")[-1]
        self.channel_id = channel_id

        return channel_id

    def _fill_textbox(self, element, text: str) -> None:
        """
        Replaces the text of a YouTube Studio textbox using the keyboard.
        Selenium's clear() sets innerHTML, which Firefox blocks on YouTube
        Studio (Trusted Types CSP: "Sink type mismatch violation").

        Args:
            element: The contenteditable textbox
            text (str): The new text
        """
        driver = element.parent
        driver.execute_script("arguments[0].scrollIntoView({block: 'center'});", element)
        try:
            element.click()
        except ElementClickInterceptedException:
            # A hashtag suggestion list from the previous box covers this one.
            driver.execute_script("arguments[0].focus();", element)
        time.sleep(0.5)
        element.send_keys(Keys.CONTROL, "a")
        element.send_keys(Keys.BACKSPACE)
        element.send_keys(text)
        time.sleep(1)

    def _safe_click(self, element) -> None:
        """Clicks an element, falling back to a script click when a popup covers it."""
        try:
            element.click()
        except ElementClickInterceptedException:
            element.parent.execute_script("arguments[0].click();", element)

    def _wait_for_upload(self, driver, timeout: int = 900) -> None:
        """
        Waits until the file has finished uploading (status no longer says
        "Uploading"), so closing the browser does not cancel the upload.

        Args:
            driver: Selenium driver on the upload dialog
            timeout (int): Maximum seconds to wait
        """
        start = time.time()
        last = ""
        while time.time() - start < timeout:
            labels = driver.find_elements(By.CSS_SELECTOR, YOUTUBE_UPLOAD_PROGRESS_CSS)
            text = " ".join(label.text for label in labels).strip()
            if text != last:
                info(f"\t=> Upload status: {text or '(not shown)'}")
                last = text
            if text and "uploading" not in text.lower():
                return
            if not labels and time.time() - start > 60:
                warning("Upload status not found on the page, continuing.")
                return
            time.sleep(5)
        warning("Timed out waiting for the upload to finish.")

    def _schedule_publish(self, driver, publish_at: datetime) -> None:
        """
        Selects "Schedule" in the visibility step and sets the publish date
        and time (in the channel's time zone shown by YouTube Studio).
        Raises if the scheduler does not show the requested date and time,
        so the video is left as a private draft instead of being published.

        Args:
            driver: Selenium driver on the visibility step
            publish_at (datetime): Local date and time to publish
        """
        # The visibility step loads its options a little after it is shown.
        expand = None
        deadline = time.time() + 30
        while expand is None and time.time() < deadline:
            for element_id in YOUTUBE_SCHEDULE_EXPAND_IDS:
                found = [e for e in driver.find_elements(By.ID, element_id) if e.is_displayed()]
                if found:
                    expand = found[0]
                    break
            else:
                time.sleep(1)
        if expand is None:
            raise RuntimeError("Could not find the Schedule option in the visibility step.")
        expand.click()
        time.sleep(2)

        lang = str(driver.execute_script("return document.documentElement.lang") or "en").lower()
        uk_style = lang.startswith("en-gb") or lang.startswith("en-in") or lang.startswith("en-au")
        if not lang.startswith("en"):
            warning(f"YouTube Studio language is '{lang}'; scheduling expects English date formats.")
        date_text = publish_at.strftime("%d %b %Y") if uk_style else publish_at.strftime("%b %d, %Y")
        time_text = publish_at.strftime("%H:%M") if uk_style else publish_at.strftime("%I:%M %p").lstrip("0")

        scheduler = driver.find_element(By.TAG_NAME, YOUTUBE_SCHEDULER_TAG)
        scheduler.find_element(By.ID, YOUTUBE_DATEPICKER_TRIGGER_ID).click()
        time.sleep(1)
        date_input = [e for e in driver.find_elements(By.CSS_SELECTOR, YOUTUBE_DATE_INPUT_CSS) if e.is_displayed()][0]
        date_input.send_keys(Keys.CONTROL, "a")
        date_input.send_keys(date_text)
        date_input.send_keys(Keys.ENTER)
        time.sleep(1.5)

        time_input = [e for e in driver.find_elements(By.CSS_SELECTOR, YOUTUBE_TIME_INPUT_CSS) if e.is_displayed()][0]
        time_input.click()
        time_input.send_keys(Keys.CONTROL, "a")
        time_input.send_keys(time_text)
        time_input.send_keys(Keys.ENTER)
        time.sleep(1.5)

        shown = " ".join(scheduler.text.split())
        shown_time = (time_input.get_attribute("value") or "").strip()
        info(f"\t=> Scheduler shows: {shown} | time field: {shown_time}")

        # Studio separates "12:15" and "AM" with a narrow no-break space (U+202F).
        normalise = lambda value: "".join(value.lower().split()).lstrip("0")
        if normalise(shown_time) != normalise(time_text):
            raise RuntimeError(f"Scheduled time not accepted (wanted {time_text}, got {shown_time!r}).")
        if str(publish_at.year) not in shown or str(publish_at.day) not in shown:
            raise RuntimeError(f"Scheduled date not accepted (wanted {date_text}, scheduler shows {shown!r}).")
        if "time in the future" in " ".join(driver.find_element(By.TAG_NAME, "body").text.lower().split()):
            raise RuntimeError("YouTube says the scheduled time is not in the future.")

    def _video_id_from_dialog(self, driver) -> str | None:
        """Returns the video ID from the link shown in the upload dialog, if any."""
        try:
            href = driver.execute_script(
                "return [...document.querySelectorAll('a')].map(a => a.href)"
                ".find(h => /youtu\\.be\\/|youtube\\.com\\/shorts\\//.test(h || '')) || null;"
            )
        except Exception:
            return None
        match = re.search(r"(?:youtu\.be/|/shorts/)([\w-]{11})", href or "")
        return match.group(1) if match else None

    def _video_id_from_list(self, driver, timeout: int = 60) -> str:
        """
        Fallback: finds this video in the channel's Shorts list by its title,
        waiting for the list to show it (the newest row can still be the
        previous upload for a while).
        """
        title = self.metadata["title"].strip()
        deadline = time.time() + timeout
        href = None
        while time.time() < deadline:
            driver.get(f"https://studio.youtube.com/channel/{self.channel_id}/videos/short")
            time.sleep(4)
            for row in driver.find_elements(By.TAG_NAME, "ytcp-video-row")[:5]:
                if title[:40] in row.text:
                    href = row.find_element(By.TAG_NAME, "a").get_attribute("href")
                    break
            if href:
                break
        if not href:
            raise RuntimeError("Could not find the uploaded video in the channel's Shorts list.")
        info(f"\t=> Extracting video ID from URL: {href}")
        return href.split("/")[-2]

    def upload_video(self, publish_at: datetime | None = None) -> bool:
        """
        Uploads the video to YouTube.

        Args:
            publish_at (datetime | None): Schedule the video to go public at
                this local time. When None, the original visibility choice is used.

        Returns:
            success (bool): Whether the upload was successful or not.
        """
        try:
            self.get_channel_id()

            driver = self.browser
            verbose = get_verbose()

            # Go to youtube.com/upload
            driver.get("https://www.youtube.com/upload")

            # Set video file
            FILE_PICKER_TAG = "ytcp-uploads-file-picker"
            file_picker = driver.find_element(By.TAG_NAME, FILE_PICKER_TAG)
            INPUT_TAG = "input"
            file_input = file_picker.find_element(By.TAG_NAME, INPUT_TAG)
            file_input.send_keys(self.video_path)

            # Wait for upload to finish
            time.sleep(5)

            # Set title
            textboxes = driver.find_elements(By.ID, YOUTUBE_TEXTBOX_ID)

            title_el = textboxes[0]
            description_el = textboxes[-1]

            if verbose:
                info("\t=> Setting title...")

            self._fill_textbox(title_el, self.metadata["title"])

            if verbose:
                info("\t=> Setting description...")

            # Set description
            time.sleep(10)
            self._fill_textbox(description_el, self.metadata["description"])

            time.sleep(0.5)

            # Set `made for kids` option
            if verbose:
                info("\t=> Setting `made for kids` option...")

            is_for_kids_checkbox = driver.find_element(
                By.NAME, YOUTUBE_MADE_FOR_KIDS_NAME
            )
            is_not_for_kids_checkbox = driver.find_element(
                By.NAME, YOUTUBE_NOT_MADE_FOR_KIDS_NAME
            )

            if not get_is_for_kids():
                self._safe_click(is_not_for_kids_checkbox)
            else:
                self._safe_click(is_for_kids_checkbox)

            time.sleep(0.5)

            # Click next
            if verbose:
                info("\t=> Clicking next...")

            next_button = driver.find_element(By.ID, YOUTUBE_NEXT_BUTTON_ID)
            self._safe_click(next_button)
            time.sleep(2)

            # Click next again
            if verbose:
                info("\t=> Clicking next again...")
            next_button = driver.find_element(By.ID, YOUTUBE_NEXT_BUTTON_ID)
            self._safe_click(next_button)

            # Wait for 2 seconds
            time.sleep(2)

            # Click next again
            if verbose:
                info("\t=> Clicking next again...")
            next_button = driver.find_element(By.ID, YOUTUBE_NEXT_BUTTON_ID)
            self._safe_click(next_button)
            time.sleep(2)

            if publish_at is not None:
                info(f"\t=> Scheduling for {publish_at.strftime('%Y-%m-%d %H:%M')}...")
                self._schedule_publish(driver, publish_at)
            else:
                # Set as unlisted
                if verbose:
                    info("\t=> Setting as unlisted...")

                radio_button = driver.find_elements(By.XPATH, YOUTUBE_RADIO_BUTTON_XPATH)
                radio_button[2].click()

            # Make sure the file finished uploading before closing the dialog
            self._wait_for_upload(driver)

            # The upload dialog shows this video's own link; read it before
            # closing, since the channel's video list can lag behind.
            dialog_id = self._video_id_from_dialog(driver)

            if verbose:
                info("\t=> Clicking done button...")

            # Click done button
            done_button = driver.find_element(By.ID, YOUTUBE_DONE_BUTTON_ID)
            self._safe_click(done_button)

            # Wait for 2 seconds
            time.sleep(2)

            # Get latest video
            if verbose:
                info("\t=> Getting video URL...")

            if dialog_id:
                video_id = dialog_id
                if verbose:
                    info(f"\t=> Video ID from the upload dialog: {video_id}")
            else:
                video_id = self._video_id_from_list(driver)

            # Build URL
            url = build_url(video_id)

            self.uploaded_video_url = url

            if verbose:
                success(f" => Uploaded Video: {url}")

            # Add video to cache
            self.add_video(
                {
                    "title": self.metadata["title"],
                    "description": self.metadata["description"],
                    "url": url,
                    "date": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                    "scheduled_for": publish_at.strftime("%Y-%m-%d %H:%M") if publish_at else None,
                }
            )

            # Close the browser
            driver.quit()

            return True
        except Exception as e:
            error(f"YouTube upload failed: {e}")
            try:
                logs_dir = os.path.join(ROOT_DIR, "logs")
                os.makedirs(logs_dir, exist_ok=True)
                shot = os.path.join(logs_dir, f"upload-error-{datetime.now():%Y%m%d-%H%M%S}.png")
                self.browser.save_screenshot(shot)
                info(f"Saved a screenshot of the failed step to {shot}")
            except Exception:
                pass
            self.browser.quit()
            return False

    def get_videos(self) -> List[dict]:
        """
        Gets the uploaded videos from the YouTube Channel.

        Returns:
            videos (List[dict]): The uploaded videos.
        """
        if not os.path.exists(get_youtube_cache_path()):
            # Create the cache file
            with open(get_youtube_cache_path(), "w") as file:
                json.dump({"videos": []}, file, indent=4)
            return []

        videos = []
        # Read the cache file
        with open(get_youtube_cache_path(), "r") as file:
            previous_json = json.loads(file.read())
            # Find our account
            accounts = previous_json["accounts"]
            for account in accounts:
                if account["id"] == self._account_uuid:
                    videos = account["videos"]

        return videos
