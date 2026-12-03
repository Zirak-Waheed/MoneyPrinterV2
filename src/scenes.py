"""
Explainer "cards" for YouTube Shorts (visual_style = "cards").

Instead of one loosely related stock photo every few seconds, the script is
split into scenes (one per sentence). Gemini decides what each scene should
show - a headline, a key point, a short list, a code snippet, a before/after
comparison or a full photo - and each scene is rendered as a 1080x1920 image
over a blurred, darkened stock photo. The scene stays on screen exactly while
its sentence is spoken.
"""
import os
import re
import json
import textwrap

from typing import List, Optional

from PIL import Image, ImageDraw, ImageFilter, ImageFont

from config import ROOT_DIR, get_fonts_dir, get_font
from status import warning

W, H = 1080, 1920
MARGIN = 80
CONTENT_TOP = 270        # cards are drawn between here ...
CONTENT_BOTTOM = 1250    # ... and here; subtitles use the band below,
                         # above YouTube's own title/channel overlay

BG_TINT = (8, 12, 28)
ACCENT = (124, 92, 255)      # purple
ACCENT_2 = (34, 211, 238)    # cyan
WHITE = (255, 255, 255)
MUTED = (190, 198, 220)
GOOD = (52, 211, 153)
BAD = (248, 113, 113)
PANEL = (17, 22, 40)
CODE_BG = (13, 17, 23)

LAYOUTS = {"title", "point", "list", "code", "compare", "photo"}

_FONT_CANDIDATES = {
    "heading": [],  # filled with the configured bold font at runtime
    "bold": [
        "/usr/share/fonts/truetype/lato/Lato-Black.ttf",
        "/usr/share/fonts/truetype/lato/Lato-Bold.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
        "/Library/Fonts/Arial Bold.ttf",
        "C:\\Windows\\Fonts\\arialbd.ttf",
    ],
    "regular": [
        "/usr/share/fonts/truetype/lato/Lato-Semibold.ttf",
        "/usr/share/fonts/truetype/lato/Lato-Medium.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
        "/Library/Fonts/Arial.ttf",
        "C:\\Windows\\Fonts\\arial.ttf",
    ],
    "mono": [
        "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationMono-Regular.ttf",
        "/Library/Fonts/Courier New.ttf",
        "C:\\Windows\\Fonts\\consola.ttf",
    ],
}
_font_cache = {}


def _font(kind: str, size: int) -> ImageFont.FreeTypeFont:
    key = (kind, size)
    if key in _font_cache:
        return _font_cache[key]
    candidates = list(_FONT_CANDIDATES[kind])
    if kind == "heading":
        candidates = [os.path.join(get_fonts_dir(), get_font())] + _FONT_CANDIDATES["bold"]
    for path in candidates:
        if os.path.exists(path):
            try:
                font = ImageFont.truetype(path, size)
                _font_cache[key] = font
                return font
            except OSError:
                continue
    font = ImageFont.load_default(size=size)
    _font_cache[key] = font
    return font


def clean_text(value, limit: int = 200) -> str:
    """Single-line text without emoji or other glyphs the fonts lack."""
    text = " ".join(str(value or "").split())
    text = "".join(ch for ch in text if ord(ch) < 0x2190 or ch in "→←✓✗•")
    return text[:limit].strip()


# --------------------------------------------------------------------------
# Planning
# --------------------------------------------------------------------------

def split_sentences(script: str) -> List[str]:
    """Splits the script into sentences; very short ones are merged forward."""
    parts = [p.strip() for p in re.split(r"(?<=[.!?])\s+", script.strip()) if p.strip()]
    merged = []
    carry = ""
    for part in parts:
        part = (carry + " " + part).strip() if carry else part
        if len(part) < 30:
            carry = part
            continue
        merged.append(part)
        carry = ""
    if carry:
        if merged:
            merged[-1] = merged[-1] + " " + carry
        else:
            merged.append(carry)
    return merged


def _parse_json_array(text: str):
    text = str(text).replace("```json", "").replace("```", "").strip()
    try:
        data = json.loads(text)
    except ValueError:
        match = re.search(r"\[.*\]", text, re.S)
        if not match:
            return None
        try:
            data = json.loads(match.group(0))
        except ValueError:
            return None
    if isinstance(data, dict):
        data = data.get("scenes")
    return data if isinstance(data, list) else None


def plan_scenes(sentences: List[str], subject: str, niche: str, generate) -> List[dict]:
    """
    Asks the LLM what each sentence's scene should show.

    Args:
        sentences: Script sentences, one scene each
        subject: Video topic
        niche: Channel niche
        generate: Function(prompt) -> str (the text LLM)

    Returns:
        scenes: One dict per sentence (layout, heading, lines, code, ...)
    """
    numbered = "\n".join(f"{i + 1}. {s}" for i, s in enumerate(sentences))
    prompt = f"""
You design the on-screen visuals of a vertical YouTube Short for a channel about: {niche}.
Video topic: {subject}

The voiceover has {len(sentences)} sentences. Each sentence gets one scene, shown while it is spoken:
{numbered}

For every sentence, choose the layout that best SHOWS the idea to students and
professionals (do not just repeat the sentence):
- "title": hook or headline. Fields: heading (max 7 words), sub (max 10 words, optional)
- "point": one key idea, stat or definition. Fields: tag (1-2 words, e.g. "KEY IDEA", "TIP", "FACT", "NEWS"), heading (max 7 words), lines (0-2 lines, max 8 words each)
- "list": steps or items. Fields: heading (max 6 words), lines (2-4 items, max 6 words each)
- "code": a tiny real code or prompt example. Fields: heading (max 6 words), lang (e.g. "python", "prompt", "bash"), code (max 8 lines, max 32 characters per line, use \\n between lines)
- "compare": before/after, wrong/right, X vs Y. Fields: heading (max 6 words), left_label, left (max 12 words), right_label, right (max 12 words)
- "photo": a concrete real-world moment (people, devices, places). Fields: heading (max 6 words)

Every scene also needs "photo": a 2-4 word stock photo search for a concrete,
photographable background that fits THIS scene (e.g. "student laptop night",
"programmer two monitors", "smartphone chat app", "server room"). Never use
abstract words like AI, intelligence, concept or technology on their own.

Rules: use at least 3 different layouts; use "code" or "compare" when the
sentence gives an example or contrast; the first scene should be "title";
the last scene (call to action) should be "point" with tag "FOLLOW". Plain
text only: no emoji, no markdown, no quotes inside values.

Return ONLY a JSON array with exactly {len(sentences)} objects, in order, e.g.
[{{"layout": "title", "heading": "...", "sub": "...", "photo": "..."}}, ...]
"""
    scenes = None
    for _ in range(2):
        try:
            scenes = _parse_json_array(generate(prompt))
        except Exception as e:
            warning(f"Scene planning failed: {e}")
            scenes = None
        if scenes:
            break

    planned = []
    for index, sentence in enumerate(sentences):
        scene = scenes[index] if scenes and index < len(scenes) and isinstance(scenes[index], dict) else {}
        layout = str(scene.get("layout", "")).lower()
        if layout not in LAYOUTS:
            layout = "title" if index == 0 else "point"
            scene = {"heading": " ".join(sentence.split()[:7]), "photo": "programmer laptop"}
        scene["layout"] = layout
        scene["text"] = sentence
        planned.append(scene)
    return planned


# --------------------------------------------------------------------------
# Rendering helpers
# --------------------------------------------------------------------------

def _cover(image: Image.Image, width: int, height: int) -> Image.Image:
    """Scales and centre-crops an image to fill width x height."""
    image = image.convert("RGB")
    scale = max(width / image.width, height / image.height)
    resized = image.resize((max(1, round(image.width * scale)), max(1, round(image.height * scale))), Image.LANCZOS)
    left = (resized.width - width) // 2
    top = (resized.height - height) // 2
    return resized.crop((left, top, left + width, top + height))


def _background(photo_path: Optional[str], blur: bool = True) -> Image.Image:
    """Blurred, darkened photo (or a plain gradient) as the scene background."""
    if photo_path and os.path.exists(photo_path):
        try:
            base = _cover(Image.open(photo_path), W, H)
            if blur:
                base = base.filter(ImageFilter.GaussianBlur(22))
            tint = Image.new("RGB", (W, H), BG_TINT)
            return Image.blend(base, tint, 0.68 if blur else 0.25)
        except Exception:
            pass
    gradient = Image.new("RGB", (W, H), BG_TINT)
    draw = ImageDraw.Draw(gradient)
    for y in range(H):
        mix = y / H
        draw.line([(0, y), (W, y)], fill=(
            round(BG_TINT[0] + 30 * mix), round(BG_TINT[1] + 10 * mix), round(BG_TINT[2] + 60 * mix)))
    return gradient


def _wrap(draw, text: str, font, max_width: int) -> List[str]:
    """Wraps text to max_width pixels."""
    words = text.split()
    lines, line = [], ""
    for word in words:
        trial = f"{line} {word}".strip()
        if draw.textlength(trial, font=font) <= max_width or not line:
            line = trial
        else:
            lines.append(line)
            line = word
    if line:
        lines.append(line)
    return lines


def _fit_text(draw, text: str, kind: str, max_width: int, sizes, max_lines: int):
    """Picks the largest font size whose wrapped text fits in max_lines."""
    for size in sizes:
        font = _font(kind, size)
        lines = _wrap(draw, text, font, max_width)
        if len(lines) <= max_lines:
            return font, lines
    font = _font(kind, sizes[-1])
    return font, _wrap(draw, text, font, max_width)[:max_lines]


def _draw_lines(draw, lines, font, x, y, fill, align="left", width=W - 2 * MARGIN, spacing=1.18) -> int:
    """Draws wrapped lines; returns the y below them."""
    line_height = round(font.size * spacing)
    for line in lines:
        lx = x
        if align == "center":
            lx = x + (width - draw.textlength(line, font=font)) / 2
        draw.text((lx, y), line, font=font, fill=fill)
        y += line_height
    return y


def _pill(draw, x, y, text, fill, font, text_fill=WHITE, pad=(26, 12)) -> int:
    """Draws a rounded label; returns its right edge."""
    width = draw.textlength(text, font=font)
    box = (x, y, x + width + 2 * pad[0], y + font.size + 2 * pad[1])
    draw.rounded_rectangle(box, radius=(box[3] - box[1]) // 2, fill=fill)
    draw.text((x + pad[0], y + pad[1] - font.size * 0.08), text, font=font, fill=text_fill)
    return box[2]


def _panel(image, box, fill=PANEL, alpha=225, radius=36):
    """Translucent rounded panel."""
    overlay = Image.new("RGBA", image.size, (0, 0, 0, 0))
    ImageDraw.Draw(overlay).rounded_rectangle(box, radius=radius, fill=fill + (alpha,))
    image.paste(Image.alpha_composite(image.convert("RGBA"), overlay).convert("RGB"))


def _chrome(image, draw, brand: str, index: int, total: int):
    """Progress segments and channel name at the top."""
    gap, top = 10, 70
    seg = (W - 2 * MARGIN - gap * (total - 1)) / max(total, 1)
    for i in range(total):
        x = MARGIN + i * (seg + gap)
        draw.rounded_rectangle((x, top, x + seg, top + 10), radius=5,
                               fill=ACCENT_2 if i <= index else (70, 78, 100))
    if brand:
        _pill(draw, MARGIN, 120, brand.upper(), ACCENT, _font("bold", 34))


# --------------------------------------------------------------------------
# Layouts
# --------------------------------------------------------------------------

def _layout_title(image, draw, scene):
    font, lines = _fit_text(draw, clean_text(scene.get("heading"), 80), "heading",
                            W - 2 * MARGIN, [124, 112, 100, 88, 76], 4)
    height = len(lines) * round(font.size * 1.18)
    sub = clean_text(scene.get("sub"), 90)
    sub_font, sub_lines = _fit_text(draw, sub, "regular", W - 2 * MARGIN, [54, 48], 2) if sub else (None, [])
    total = height + (40 + len(sub_lines) * 64 if sub else 0) + 50
    y = CONTENT_TOP + (CONTENT_BOTTOM - CONTENT_TOP - total) // 2
    y = _draw_lines(draw, lines, font, MARGIN, y, WHITE, align="center")
    draw.rounded_rectangle((W / 2 - 90, y + 14, W / 2 + 90, y + 28), radius=7, fill=ACCENT_2)
    if sub:
        _draw_lines(draw, sub_lines, sub_font, MARGIN, y + 70, MUTED, align="center")


def _layout_point(image, draw, scene):
    tag = clean_text(scene.get("tag") or "KEY IDEA", 20).upper()
    font, lines = _fit_text(draw, clean_text(scene.get("heading"), 80), "heading",
                            W - 2 * MARGIN - 80, [96, 86, 76, 66], 4)
    extra = [clean_text(l, 70) for l in (scene.get("lines") or [])[:2] if clean_text(l)]
    body_font = _font("regular", 50)
    body = [w for l in extra for w in _wrap(draw, l, body_font, W - 2 * MARGIN - 80)][:4]
    height = 90 + len(lines) * round(font.size * 1.18) + (30 + len(body) * 62 if body else 0) + 60
    top = CONTENT_TOP + (CONTENT_BOTTOM - CONTENT_TOP - height) // 2
    _panel(image, (MARGIN - 10, top, W - MARGIN + 10, top + height))
    draw = ImageDraw.Draw(image)
    draw.rounded_rectangle((MARGIN - 10, top, MARGIN + 4, top + height), radius=7, fill=ACCENT_2)
    _pill(draw, MARGIN + 40, top + 40, tag, ACCENT, _font("bold", 36))
    y = _draw_lines(draw, lines, font, MARGIN + 40, top + 120, WHITE)
    if body:
        _draw_lines(draw, body, body_font, MARGIN + 40, y + 20, MUTED)


def _layout_list(image, draw, scene):
    head_font, head = _fit_text(draw, clean_text(scene.get("heading"), 70), "heading",
                                W - 2 * MARGIN, [84, 74, 64], 2)
    items = [clean_text(l, 60) for l in (scene.get("lines") or [])[:4] if clean_text(l)] or [clean_text(scene.get("text"), 60)]
    item_font = _font("bold", 52)
    wrapped = [_wrap(draw, item, item_font, W - 2 * MARGIN - 150)[:2] for item in items]
    rows = sum(max(1, len(w)) * 64 + 60 for w in wrapped)
    height = len(head) * round(head_font.size * 1.18) + 50 + rows
    y = CONTENT_TOP + (CONTENT_BOTTOM - CONTENT_TOP - height) // 2
    y = _draw_lines(draw, head, head_font, MARGIN, y, WHITE) + 40
    for number, lines in enumerate(wrapped, 1):
        row_h = max(1, len(lines)) * 64 + 36
        _panel(image, (MARGIN, y, W - MARGIN, y + row_h), alpha=210, radius=28)
        draw = ImageDraw.Draw(image)
        draw.ellipse((MARGIN + 24, y + row_h / 2 - 34, MARGIN + 92, y + row_h / 2 + 34), fill=ACCENT)
        n = str(number)
        num_font = _font("bold", 40)
        draw.text((MARGIN + 58 - draw.textlength(n, font=num_font) / 2, y + row_h / 2 - 25), n, font=num_font, fill=WHITE)
        _draw_lines(draw, lines, item_font, MARGIN + 120, y + 18, WHITE, spacing=1.23)
        y += row_h + 24


_KEYWORDS = r"\b(?:def|return|import|from|class|for|in|if|else|elif|while|const|let|var|function|async|await|print|True|False|None|pip|npm|git)\b"


def _layout_code(image, draw, scene):
    head_font, head = _fit_text(draw, clean_text(scene.get("heading"), 70), "heading",
                                W - 2 * MARGIN, [80, 70, 62], 2)
    raw = str(scene.get("code") or "").replace("\\n", "\n")
    code_lines = []
    for line in raw.splitlines():
        line = "".join(ch for ch in line.rstrip() if ord(ch) < 0x2190)
        code_lines.extend(textwrap.wrap(line, 34, subsequent_indent="  ", drop_whitespace=False) or [""])
    code_lines = code_lines[:10] or [clean_text(scene.get("text"), 34)]
    mono = _font("mono", 42)
    line_h = 58
    box_h = 110 + len(code_lines) * line_h + 40
    height = len(head) * round(head_font.size * 1.18) + 40 + box_h
    y = CONTENT_TOP + (CONTENT_BOTTOM - CONTENT_TOP - height) // 2
    y = _draw_lines(draw, head, head_font, MARGIN, y, WHITE) + 40
    _panel(image, (MARGIN - 20, y, W - MARGIN + 20, y + box_h), fill=CODE_BG, alpha=245, radius=28)
    draw = ImageDraw.Draw(image)
    for i, color in enumerate([(255, 95, 86), (255, 189, 46), (39, 201, 63)]):
        draw.ellipse((MARGIN + 10 + i * 40, y + 34, MARGIN + 36 + i * 40, y + 60), fill=color)
    lang = clean_text(scene.get("lang") or "code", 16)
    draw.text((W - MARGIN - draw.textlength(lang, font=_font("regular", 32)), y + 28), lang,
              font=_font("regular", 32), fill=(120, 130, 150))
    # Only colour keywords in real code, not in prompts written in English.
    is_code = lang.lower() not in {"prompt", "text", "chatgpt", "english", "plain"}
    cy = y + 100
    for line in code_lines:
        x = MARGIN + 10
        stripped = line.lstrip()
        if not is_code:
            draw.text((x, cy), line, font=mono, fill=(230, 237, 243))
        elif stripped.startswith(("#", "//")):
            draw.text((x, cy), line, font=mono, fill=(110, 118, 129))
        else:
            for token in re.split(r"(\"[^\"]*\"|'[^']*'|" + _KEYWORDS + r")", line):
                if not token:
                    continue
                if token[:1] in "\"'":
                    color = (165, 214, 255)
                elif re.fullmatch(_KEYWORDS, token):
                    color = (255, 123, 114)
                else:
                    color = (230, 237, 243)
                draw.text((x, cy), token, font=mono, fill=color)
                x += draw.textlength(token, font=mono)
        cy += line_h


def _layout_compare(image, draw, scene):
    head_font, head = _fit_text(draw, clean_text(scene.get("heading"), 70), "heading",
                                W - 2 * MARGIN, [80, 70, 62], 2)
    body_font = _font("regular", 50)
    blocks = []
    for label_key, text_key, color, default in (("left_label", "left", BAD, "BEFORE"), ("right_label", "right", GOOD, "AFTER")):
        label = clean_text(scene.get(label_key) or default, 24).upper()
        lines = _wrap(draw, clean_text(scene.get(text_key), 120), body_font, W - 2 * MARGIN - 80)[:4]
        blocks.append((label, lines, color))
    heights = [110 + max(1, len(lines)) * 62 + 40 for _, lines, _ in blocks]
    height = len(head) * round(head_font.size * 1.18) + 40 + sum(heights) + 90
    y = CONTENT_TOP + (CONTENT_BOTTOM - CONTENT_TOP - height) // 2
    y = _draw_lines(draw, head, head_font, MARGIN, y, WHITE) + 40
    for i, ((label, lines, color), block_h) in enumerate(zip(blocks, heights)):
        _panel(image, (MARGIN, y, W - MARGIN, y + block_h), alpha=215, radius=30)
        draw = ImageDraw.Draw(image)
        draw.rounded_rectangle((MARGIN, y, MARGIN + 14, y + block_h), radius=7, fill=color)
        _pill(draw, MARGIN + 40, y + 30, label, color, _font("bold", 34), text_fill=BG_TINT)
        _draw_lines(draw, lines, body_font, MARGIN + 40, y + 105, WHITE)
        y += block_h
        if i == 0:
            arrow = "↓"
            arrow_font = _font("bold", 60)
            draw.text((W / 2 - draw.textlength(arrow, font=arrow_font) / 2, y + 5), arrow, font=arrow_font, fill=ACCENT_2)
            y += 90


def _layout_photo(image, draw, scene):
    heading = clean_text(scene.get("heading"), 60)
    if not heading:
        return
    font, lines = _fit_text(draw, heading, "heading", W - 2 * MARGIN - 60, [84, 74, 64], 3)
    height = len(lines) * round(font.size * 1.18) + 70
    top = CONTENT_TOP + 60
    _panel(image, (MARGIN - 10, top, W - MARGIN + 10, top + height), fill=BG_TINT, alpha=200)
    draw = ImageDraw.Draw(image)
    _draw_lines(draw, lines, font, MARGIN + 20, top + 35, WHITE)


def _layout_screenshot(image, draw, scene, screenshot_path):
    heading = clean_text(scene.get("heading"), 70)
    y = CONTENT_TOP - 40
    if heading:
        font, lines = _fit_text(draw, heading, "heading", W - 2 * MARGIN, [76, 66, 58], 2)
        y = _draw_lines(draw, lines, font, MARGIN, y, WHITE) + 30
    shot = Image.open(screenshot_path).convert("RGB")
    frame_w = W - 2 * MARGIN
    frame_h = CONTENT_BOTTOM + 60 - y
    shot = _cover(shot.crop((0, 0, shot.width, min(shot.height, round(shot.width * frame_h / frame_w)))), frame_w, frame_h)
    mask = Image.new("L", shot.size, 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, frame_w, frame_h), radius=30, fill=255)
    shadow = Image.new("RGBA", image.size, (0, 0, 0, 0))
    ImageDraw.Draw(shadow).rounded_rectangle((MARGIN + 10, y + 20, MARGIN + frame_w + 10, y + frame_h + 20), radius=30, fill=(0, 0, 0, 150))
    shadow = shadow.filter(ImageFilter.GaussianBlur(18))
    image.paste(Image.alpha_composite(image.convert("RGBA"), shadow).convert("RGB"))
    image.paste(shot, (MARGIN, y), mask)
    ImageDraw.Draw(image).rounded_rectangle((MARGIN, y, MARGIN + frame_w, y + frame_h), radius=30, outline=ACCENT_2, width=4)


def render_scene(scene: dict, out_path: str, photo_path: Optional[str] = None,
                 screenshot_path: Optional[str] = None, brand: str = "",
                 index: int = 0, total: int = 1) -> str:
    """
    Renders one scene to a 1080x1920 PNG.

    Args:
        scene: Planned scene (see plan_scenes)
        out_path: Where to write the PNG
        photo_path: Background stock photo (optional)
        screenshot_path: Page screenshot to frame (screenshot scenes only)
        brand: Channel name shown at the top
        index, total: Position for the progress bar

    Returns:
        out_path
    """
    layout = scene.get("layout", "point")
    if screenshot_path:
        image = _background(screenshot_path, blur=True)
    else:
        image = _background(photo_path, blur=(layout != "photo"))
    if layout == "photo" and not screenshot_path:
        # Darken the top and bottom so the heading and subtitles stay readable.
        shade = Image.new("L", (1, H))
        for y in range(H):
            edge = max(0.0, 1 - min(y, H - y) / 700)
            shade.putpixel((0, y), round(190 * edge))
        image = Image.composite(Image.new("RGB", (W, H), BG_TINT), image, shade.resize((W, H)))

    draw = ImageDraw.Draw(image)
    _chrome(image, draw, brand, index, total)
    draw = ImageDraw.Draw(image)

    if screenshot_path:
        _layout_screenshot(image, draw, scene, screenshot_path)
    else:
        {
            "title": _layout_title,
            "point": _layout_point,
            "list": _layout_list,
            "code": _layout_code,
            "compare": _layout_compare,
            "photo": _layout_photo,
        }.get(layout, _layout_point)(image, draw, scene)

    image.save(out_path)
    return out_path


def scene_durations(sentences: List[str], total: float) -> List[float]:
    """Splits the voiceover length across scenes by sentence length."""
    weights = [max(len(s), 1) for s in sentences]
    scale = total / sum(weights)
    return [w * scale for w in weights]
