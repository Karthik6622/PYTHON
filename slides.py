"""Draws the teaching slides (video frames) and writes the matching PowerPoint file."""

import re

from PIL import Image, ImageDraw, ImageFont
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.util import Inches, Pt

from script_a import FIRST_TEST

W, H = 1920, 1080
NAVY, CARD, GREEN, WHITE, GREY, YELLOW = (13, 22, 38), (27, 43, 68), (46, 204, 113), (255, 255, 255), (160, 178, 200), (255, 209, 102)


def font(size, name="seguisb.ttf"):
    return ImageFont.truetype(f"C:/Windows/Fonts/{name}", size)


def wrap(draw, text, face, width):
    lines = []
    for part in text.split("\n"):
        line = ""
        for word in part.split():
            trial = f"{line} {word}".strip()
            if line and draw.textlength(trial, font=face) > width:
                lines.append(line)
                line = word
            else:
                line = trial
        lines.append(line)
    return lines


def base(lesson, heading=None):
    image = Image.new("RGB", (W, H), NAVY)
    draw = ImageDraw.Draw(image)
    draw.rectangle([0, 0, W, 10], fill=GREEN)
    draw.text((80, H - 70), f"RK Tech Learning  |  Lesson {lesson}", font=font(30), fill=GREY)
    if heading:
        draw.text((110, 90), heading, font=font(72, "seguibl.ttf"), fill=WHITE)
        draw.rectangle([112, 200, 312, 208], fill=GREEN)
    return image, draw


def centred(draw, text, y, face, colour, width=1500, gap=1.3):
    for line in wrap(draw, text, face, width):
        draw.text((W // 2, y), line, font=face, fill=colour, anchor="mm")
        y += int(face.size * gap)
    return y


def fit_line(draw, text, x, y, width, height):
    """Writes bullet text inside its card: one line if it fits, two if the card is tall enough, else smaller."""
    size, lines = 46, [text]
    while any(draw.textlength(line, font=font(size)) > width for line in lines):
        if len(lines) == 1 and height >= 90:
            size, words = 38, text.split()
            cut = min(range(1, len(words)), key=lambda i: max(len(" ".join(words[:i])), len(" ".join(words[i:]))))
            lines = [" ".join(words[:cut]), " ".join(words[cut:])]
        else:
            size -= 2
    for i, line in enumerate(lines):
        draw.text((x, y + (i - (len(lines) - 1) / 2) * size * 1.2), line, font=font(size), fill=WHITE, anchor="lm")


BAND = 940


def band(chapter, pairs):
    """The strip under the screen: what this part is about, and what the words on screen mean. Nothing is covered."""
    image = Image.new("RGB", (W, H - BAND), NAVY)
    draw = ImageDraw.Draw(image)
    draw.rectangle([0, 0, W, 4], fill=GREEN)
    draw.text((30, 28), chapter or "Follow along", font=font(30, "seguisb.ttf"), fill=GREEN, anchor="lm")
    for size in (32, 28, 24, 20):
        mono, plain = font(size, "consolab.ttf"), font(size)
        rows, x = [[]], 30
        for term, meaning in pairs:
            width = draw.textlength(term, font=mono) + 14 + draw.textlength(meaning, font=plain)
            if x + width > W - 30 and rows[-1]:
                rows.append([])
                x = 30
            rows[-1].append((x, term, meaning))
            x += width + 60
        if len(rows) <= 2 and x <= W:
            break
    for row, entries in enumerate(rows[:2]):
        y = 72 + row * 44
        for x, term, meaning in entries:
            draw.text((x, y), term, font=mono, fill=YELLOW, anchor="lm")
            draw.text((x + draw.textlength(term, font=mono) + 14, y), meaning, font=plain, fill=WHITE, anchor="lm")
    return image


def bullet(draw, title, detail, y, height):
    """A heading with its explanation underneath, both kept inside the card."""
    plain, head_plain = (re.sub(r"\W", "", x).lower() for x in (detail, title))
    if head_plain in plain and len(plain) - len(head_plain) < 70:
        detail = ""
    if not detail:
        fit_line(draw, title, 205, y + height // 2, 1560, height)
        return
    for big, small in ((38, 28), (34, 26), (30, 24), (26, 21), (23, 19), (20, 17)):
        head = wrap(draw, title, font(big, "seguisb.ttf"), 1560)
        body = wrap(draw, detail, font(small), 1560)
        total = len(head) * big * 1.25 + len(body) * small * 1.3 + 4
        if total <= height - 12:
            break
    top = y + (height - total) / 2
    for line in head:
        draw.text((205, top), line, font=font(big, "seguisb.ttf"), fill=WHITE)
        top += big * 1.25
    top += 4
    for line in body:
        draw.text((205, top), line, font=font(small), fill=GREY)
        top += small * 1.3


def slide(lesson, kind, heading, items, shown, code=FIRST_TEST, details=None):
    """The slide as it looks while step number `shown` (0-based) is being explained."""
    if kind == "title":
        image, draw = base(lesson)
        draw.text((W // 2, 250), "RK TECH LEARNING", font=font(40), fill=GREEN, anchor="mm")
        y = centred(draw, heading, 420, font(108, "seguibl.ttf"), WHITE, 1700, 1.25)
        draw.rounded_rectangle([W // 2 - 340, y + 40, W // 2 + 340, y + 130], 45, fill=CARD)
        draw.text((W // 2, y + 85), f"Playwright + TypeScript  •  Lesson {lesson}", font=font(36), fill=GREY, anchor="mm")
        return image
    image, draw = base(lesson, heading)
    visible = [x for x in items[:shown + 1] if x]
    if kind == "bullets":
        step = min(172, 760 // max(1, sum(1 for x in items if x)))
        shown_details = [d for d, x in zip(details or items, items) if x]
        for i, text in enumerate(visible):
            y = 250 + i * step
            newest = i == len(visible) - 1
            draw.rounded_rectangle([110, y, 1810, y + step - 18], 18, fill=CARD, outline=GREEN if newest else None, width=4)
            draw.ellipse([145, y + (step - 22) // 2 - 12, 169, y + (step - 22) // 2 + 12], fill=GREEN)
            bullet(draw, text, shown_details[i], y, step - 22)
    elif kind == "flow":
        total = sum(1 for x in items if x)
        step = 760 // total
        for i, text in enumerate(visible):
            y = 260 + i * step
            newest = i == len(visible) - 1
            draw.rounded_rectangle([460, y, 1460, y + step - 46], 20, fill=GREEN if newest else CARD, outline=GREEN, width=3)
            draw.text((W // 2, y + (step - 46) // 2), text, font=font(42), fill=NAVY if newest else WHITE, anchor="mm")
            if i:
                draw.polygon([(W // 2 - 20, y - 36), (W // 2 + 20, y - 36), (W // 2, y - 8)], fill=GREY)
    elif kind == "code":
        highlight, note = items[shown]
        rows = code.split("\n")
        step = min(55, 400 // len(rows))
        mono = font(min(34, int(step * 0.68)), "consola.ttf")
        draw.rounded_rectangle([90, 250, 1830, 715], 20, fill=(8, 13, 24))
        for number, line in enumerate(rows, 1):
            y = 280 + (number - 1) * step
            if number in highlight:
                draw.rectangle([100, y - 5, 1820, y + step - 10], fill=(40, 72, 60))
            draw.text((125, y), str(number), font=mono, fill=(90, 105, 130))
            draw.text((185, y), line, font=mono, fill=WHITE if number in highlight or not highlight else (120, 138, 165))
        if note:
            term, meaning = note
            draw.rounded_rectangle([90, 745, 1830, 935], 22, fill=CARD, outline=YELLOW, width=4)
            draw.text((135, 800), term, font=font(46, "consolab.ttf"), fill=YELLOW, anchor="lm")
            draw.text((135, 880), meaning, font=font(48), fill=WHITE, anchor="lm")
    elif kind == "question":
        text = visible[-1] if visible else ""
        draw.rounded_rectangle([230, 330, 1690, 760], 40, fill=CARD, outline=GREEN, width=6)
        centred(draw, text, 480, font(68, "seguibl.ttf"), WHITE, 1300, 1.5)
        draw.rounded_rectangle([W // 2 - 200, 830, W // 2 + 200, 930], 50, fill=(204, 0, 0))
        draw.text((W // 2, 880), "SUBSCRIBE", font=font(46, "seguibl.ttf"), fill=WHITE, anchor="mm")
    return image


def term_card(pairs):
    """Transparent overlay that explains the words currently on screen."""
    layer = Image.new("RGBA", (W, H))
    draw = ImageDraw.Draw(layer)
    mono, plain = font(44, "consolab.ttf"), font(42)
    left = max(draw.textlength(t, font=mono) for t, _ in pairs) + 40
    width = left + max(draw.textlength(m, font=plain) for _, m in pairs) + 60
    height = 30 + 70 * len(pairs)
    x, y = (W - width) / 2, H - height - 24
    draw.rounded_rectangle([x, y, x + width, y + height], 20, fill=NAVY + (242,), outline=GREEN + (255,), width=3)
    for i, (term, meaning) in enumerate(pairs):
        row = y + 50 + i * 70
        draw.text((x + 30, row), term, font=mono, fill=YELLOW, anchor="lm")
        draw.text((x + 30 + left, row), meaning, font=plain, fill=WHITE, anchor="lm")
    return layer


def powerpoint(spec, path):
    """Same teaching points as the video, one PowerPoint slide per section, narration in the notes."""
    deck = Presentation()
    deck.slide_width, deck.slide_height = Inches(13.333), Inches(7.5)
    for kind, heading, steps, *extra in spec["intro"] + spec["outro"]:
        source = extra[0] if extra else FIRST_TEST
        page = deck.slides.add_slide(deck.slide_layouts[6])
        page.background.fill.solid()
        page.background.fill.fore_color.rgb = RGBColor(*NAVY)

        def box(text, top, height, size, colour, mono=False):
            frame = page.shapes.add_textbox(Inches(0.8), Inches(top), Inches(11.7), Inches(height)).text_frame
            frame.word_wrap = True
            frame.text = text
            for paragraph in frame.paragraphs:
                paragraph.font.size, paragraph.font.color.rgb = Pt(size), RGBColor(*colour)
                paragraph.font.name = "Consolas" if mono else "Segoe UI"

        box(heading.replace("\n", " "), 0.5, 1.2, 40, GREEN)
        items = [item for _, item in steps if item]
        if kind == "code":
            box(source, 1.8, 2.8, 15 if source.count("\n") < 8 else 11, WHITE, True)
            box("\n".join(f"{n[0]}  -  {n[1]}" for _, n in items if n), 4.6, 2.6, 15, YELLOW)
        elif items:
            box("\n".join(f"•  {item}" for item in items), 2.0, 5, 26, WHITE)
        page.notes_slide.notes_text_frame.text = "\n\n".join(say for say, _ in steps)
    deck.save(path)
