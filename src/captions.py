"""
Word-timed captions for Shorts (caption_style = "words").

Whisper is only used for timing. The words shown are taken from the script, so
names like "ChatGPT" or "None" are spelled the way the script wrote them
instead of how Whisper heard them ("chat GPT", "none"). Captions are shown a
few words at a time and pop in when they appear.

Idea adapted from MoneyPrinterTurbo (MIT, github.com/harry0703/MoneyPrinterTurbo):
its subtitle correction against the script and its spring animation.
"""
import math
import re
from difflib import SequenceMatcher

import numpy as np
from PIL import Image, ImageDraw, ImageFont


def _norm(word: str) -> str:
    return re.sub(r"[^\w]", "", word.lower())


def whisper_words(audio_path: str, model_name: str, device: str, compute_type: str) -> list:
    """Return [(word, start, end), ...] for the audio, using faster-whisper."""
    from faster_whisper import WhisperModel

    model = WhisperModel(model_name, device=device, compute_type=compute_type)
    segments, _ = model.transcribe(audio_path, vad_filter=True, word_timestamps=True)
    words = []
    for segment in segments:
        for w in segment.words or []:
            if w.word.strip():
                words.append((w.word.strip(), float(w.start), float(w.end)))
    return words


def _spread(words: list, start: float, end: float) -> list:
    """Share [start, end] between words in proportion to their length."""
    weights = [max(len(_norm(w)), 1) for w in words]
    total = sum(weights)
    out, t = [], start
    for w, weight in zip(words, weights):
        step = (end - start) * weight / total
        out.append((w, t, t + step))
        t += step
    return out


def align_to_script(script: str, heard: list) -> list:
    """Give every script word the timing of the matching Whisper word(s)."""
    script_words = script.split()
    if not script_words or not heard:
        return []

    a = [_norm(w) for w in script_words]
    b = [_norm(w) for w, _, _ in heard]
    timed = []
    for tag, i1, i2, j1, j2 in SequenceMatcher(None, a, b, autojunk=False).get_opcodes():
        if tag == "equal":
            for k in range(i2 - i1):
                _, s, e = heard[j1 + k]
                timed.append((script_words[i1 + k], s, e))
        elif tag == "replace":
            timed += _spread(script_words[i1:i2], heard[j1][1], heard[j2 - 1][2])
        elif tag == "delete":
            # Script words Whisper missed: fit them into the gap around them.
            start = timed[-1][2] if timed else heard[0][1]
            end = heard[j1][1] if j1 < len(heard) else start + 0.3 * (i2 - i1)
            timed += _spread(script_words[i1:i2], start, max(end, start + 0.1 * (i2 - i1)))
        # "insert" = words only Whisper heard; nothing to show.
    return timed


def chunk(timed: list, max_words: int = 3, max_chars: int = 18, max_gap: float = 0.8) -> list:
    """Group timed words into short captions: [(text, start, end), ...]."""
    chunks, current = [], []
    for i, (word, start, end) in enumerate(timed):
        if current:
            text = " ".join(w for w, _, _ in current + [(word, 0, 0)])
            if len(current) >= max_words or len(text) > max_chars or start - current[-1][2] > max_gap:
                chunks.append(current)
                current = []
        current.append((word, start, end))
        if re.search(r"[.?!,:;]$", word):
            chunks.append(current)
            current = []
    if current:
        chunks.append(current)

    out = []
    for n, group in enumerate(chunks):
        text = " ".join(w for w, _, _ in group).rstrip(",;:")
        start, end = group[0][1], group[-1][2]
        # Hold a caption until the next one unless there is a real pause.
        if n + 1 < len(chunks):
            nxt = chunks[n + 1][0][1]
            if nxt - end <= max_gap:
                end = nxt
        out.append((text, start, max(end, start + 0.15)))
    return out


def _pop_scale(t: float, duration: float = 0.18) -> float:
    """Spring curve: grows from small, overshoots a little, settles at 1."""
    if t >= duration:
        return 1.0
    p = max(t, 0.0) / duration
    return min(max(1.0 - math.exp(-6.0 * p) * math.cos(2.5 * math.pi * p), 0.05), 1.35)


def _scale_on_canvas(frame: np.ndarray, scale: float) -> np.ndarray:
    """Scale a frame (or 0..1 mask) around its centre, keeping its size."""
    h, w = frame.shape[:2]
    size = (max(1, round(w * scale)), max(1, round(h * scale)))
    offset = ((w - size[0]) // 2, (h - size[1]) // 2)  # negative = cropped
    if frame.ndim == 2:
        img = Image.fromarray(np.clip(frame * 255, 0, 255).astype(np.uint8)).resize(size)
        canvas = Image.new("L", (w, h), 0)
        canvas.paste(img, offset)
        return (np.asarray(canvas) / 255.0).astype(frame.dtype)
    img = Image.fromarray(frame.astype(np.uint8)).resize(size)
    canvas = Image.new(img.mode, (w, h))
    canvas.paste(img, offset)
    return np.asarray(canvas).astype(frame.dtype)


def pop_in(clip):
    """Apply the pop-in animation to a caption clip (colour frame and mask)."""
    def fx(get_frame, t):
        frame = get_frame(t)
        scale = _pop_scale(t)
        return frame if scale == 1.0 else _scale_on_canvas(frame, scale)

    return clip.fl(fx, apply_to=["mask"])


def _wrap(text: str, font, max_width: int) -> list:
    lines, line = [], ""
    for word in text.split():
        trial = f"{line} {word}".strip()
        if not line or font.getlength(trial) <= max_width:
            line = trial
        else:
            lines.append(line)
            line = word
    return lines + ([line] if line else [])


def text_clip(text: str, font_path: str, fontsize: int, color: str,
              stroke_color: str = "black", stroke_width: int = 4, size=(920, 250)):
    """
    Centred, wrapped text with an outline, drawn with PIL, as a MoviePy clip
    with a transparency mask. Replaces TextClip, so captions do not need
    ImageMagick (whose default security policy on newer systems blocks the
    temporary file TextClip passes to it).
    """
    from moviepy.editor import ImageClip

    w, h = size
    max_width = w - 2 * stroke_width
    while True:
        font = ImageFont.truetype(font_path, fontsize)
        lines = _wrap(text, font, max_width)
        line_h = round(fontsize * 1.15)
        fits = all(font.getlength(l) <= max_width for l in lines) and line_h * len(lines) <= h
        if fits or fontsize <= 24:
            break
        fontsize -= 4  # shrink long captions instead of cutting them off

    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    y = (h - line_h * len(lines)) / 2 + line_h / 2
    for line in lines:
        draw.text((w / 2, y), line, font=font, fill=color, anchor="mm",
                  stroke_width=stroke_width, stroke_fill=stroke_color)
        y += line_h

    rgba = np.array(img)
    mask = ImageClip(rgba[:, :, 3] / 255.0, ismask=True)
    return ImageClip(rgba[:, :, :3]).set_mask(mask)


def caption_clips(captions: list, make_text, position) -> list:
    """Build one animated clip per caption with make_text(text) -> clip."""
    clips = []
    for text, start, end in captions:
        clip = make_text(text).set_start(start).set_duration(end - start).set_position(position)
        clips.append(pop_in(clip))
    return clips
