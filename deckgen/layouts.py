"""Editable widescreen layouts. Coordinates are inches, type sizes are points.

The widescreen geometry, blank layout and text helper pattern are adapted from the
course's slide_kit.py (Ed Donner, MIT License). See THIRD_PARTY_NOTICES.md.
"""
import re

from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, MSO_AUTO_SIZE, PP_ALIGN
from pptx.oxml.xmlchemy import OxmlElement
from pptx.util import Inches, Pt

from .schema import Application, Example, Mechanism, LEVELS

NAVY, TEAL, MINT = "102942", "006D69", "65E1C6"
WHITE, PAPER, PALE, MUTED = "FFFFFF", "F5F8FA", "DDF3EF", "455F72"
W, H = 40 / 3, 7.5
rgb = RGBColor.from_string
LABELS = dict(zip(LEVELS, ["אבני בניין", "תזמור", "סוכן", "מסגרת לסוכן"]))


def fill(obj, color):
    obj.fill.solid()
    obj.fill.fore_color.rgb = rgb(color)


def block(slide, x, y, w, h, color, kind=MSO_SHAPE.RECTANGLE):
    shape = slide.shapes.add_shape(kind, *map(Inches, (x, y, w, h)))
    shape.shadow.inherit = False
    shape.line.fill.background()
    fill(shape, color)
    return shape


def write(frame, text, size, color=NAVY, bold=False, rtl=True, mono=False):
    """Set paragraph direction separately from physical alignment and font."""
    frame.clear()
    frame.auto_size = MSO_AUTO_SIZE.NONE
    frame.word_wrap = not mono
    frame.vertical_anchor = MSO_ANCHOR.MIDDLE
    frame.margin_top = frame.margin_bottom = 0
    frame.margin_left = frame.margin_right = 0
    for index, line in enumerate(text.split("\n")):
        p = frame.add_paragraph() if index else frame.paragraphs[0]
        p.alignment = PP_ALIGN.RIGHT if rtl else PP_ALIGN.LEFT
        p._p.get_or_add_pPr().set("rtl", "1" if rtl else "0")
        p.space_before = p.space_after = Pt(0)
        p.line_spacing = 1.0 if mono else 1.06
        # PowerPoint otherwise splits digits from Latin course identifiers and
        # reverses the word order of English phrases inside Hebrew text.
        parts = re.split(r"(@?[A-Za-z][A-Za-z0-9_]*(?:[ -][A-Za-z0-9_]+)*)", line) if rtl else [line]
        for part in parts:
            if not part and line:
                continue
            latin = bool(re.match("@?[A-Za-z]", part))
            run = p.add_run()
            run.text = part
            font = run.font
            font.name = "Consolas" if mono else "Arial"
            font.size, font.bold = Pt(size), bold
            font.color.rgb = rgb(color)
            props = run._r.get_or_add_rPr()
            props.set("lang", "he-IL" if rtl and not latin else "en-US")
            cs = OxmlElement("a:cs")
            cs.set("typeface", font.name)
            props.append(cs)
            if rtl and latin:
                direction = OxmlElement("a:rtl")
                direction.set("val", "0")
                props.append(direction)



def box(slide, name, x, y, w, h, text, size=22, **style):
    shape = slide.shapes.add_textbox(*map(Inches, (x, y, w, h)))
    shape.name = name
    write(shape.text_frame, text, size, **style)
    return shape


def diagram(slide, spec):
    # An arrow-delimited line or a list of labels reads from right to left.
    labels = [v.strip() for line in spec.content for v in line.split("←")]
    if not all(labels) or len(labels) > 5:
        raise ValueError("Diagram expects one to five labelled nodes")
    step = 12.8 / len(labels)
    dense = max(map(len, labels)) > 30
    height = 3.4 if dense else 2.33
    inset = .09 if dense else .14
    for i, label in enumerate(labels):
        x = W - .55 - step * (i + 1) + .56
        block(slide, x, 2.63, step - .56, height, NAVY if not i else WHITE)
        block(slide, x, 2.63, step - .56, .07, TEAL if i else MINT)
        box(slide, "step", x+.19, 2.87, 1, .4, f"{i+1:02}", 20,
            rtl=False, color=TEAL if i else MINT, bold=True)
        box(slide, f"node-{i}", x+inset, 3.35, step-.56-2*inset, height-1.07, label, 23,
            bold=True, color=NAVY if i else WHITE)
        if i:
            block(slide, x+step-.49, 2.48+height/2, .42, .3, TEAL, MSO_SHAPE.LEFT_ARROW)


def comparison(slide, specs, offset=0):
    # Use the deck's own level details when available. The small preview has
    # no mechanism/application slides, so it displays just the API index.
    apis = {s.level: s.api[0] for s in specs if isinstance(s, Mechanism)}
    uses = {s.level: s.use_case for s in specs if isinstance(s, Application)}
    rows = [["מקרה שימוש", "API", "רמה"]]
    defaults = ["ChatOpenAI", "StateGraph", "create_agent", "create_deep_agent"]
    for level, default in zip(LEVELS, defaults):
        rows.append([uses.get(level, ""), apis.get(level, default), LABELS[level]])
    if not uses:
        rows = [row[1:] for row in rows]
    duties = {s.level: (s.developer, s.saves) for s in specs if isinstance(s, Application)}
    detailed = len(duties) == len(LEVELS) and all(all(pair) for pair in duties.values())
    if detailed:
        rows = [["באחריות המפתח", "מה נחסך", *rows[0][1:]]] + [
            [*duties[level], *row[1:]] for level, row in zip(LEVELS, rows[1:])]
    shape = slide.shapes.add_table(len(rows), len(rows[0]), Inches(.56),
                                   Inches(2.55+offset), Inches(12.21), Inches(3.72-offset))
    shape.name = "comparison"
    if detailed:
        for column, width in zip(shape.table.columns, (4.0, 3.85, 2.55, 1.81)):
            column.width = Inches(width)
    elif uses and offset:
        for column, width in zip(shape.table.columns, (6.1, 3.45, 2.66)):
            column.width = Inches(width)
    for r, row in enumerate(rows):
        for c, value in enumerate(row):
            cell = shape.table.cell(r, c)
            fill(cell, NAVY if not r else (WHITE if r % 2 else PALE))
            api = c == len(row)-2
            write(cell.text_frame, value, 16 if offset or detailed else 18, WHITE if not r else NAVY,
                  bold=not r or c == len(row)-1, rtl=not api, mono=api and bool(r))
            cell.margin_left = cell.margin_right = Inches(.2)


def example(slide, spec, offset=0, code_size=16):
    top = 2.43 + offset
    height = 4.04 - offset + (.15 if offset else 0)
    block(slide, .56, top, 8.68, height, NAVY)
    block(slide, .56, top, .07, height, TEAL)
    box(slide, "code", .8, top+.1, 8.32, height-.2, spec.code, code_size,
        rtl=False, mono=True, color=WHITE)
    block(slide, 9.47, top, 3.3, height, PALE)
    for i, (label, value) in enumerate([
        ("קלט", spec.input),
        ("פלט שנמדד" if spec.output_kind == "measured" else "פלט להמחשה",
         ", ".join(spec.expected_output) or "[]")
    ]):
        y = top+.39 + i*(height/2-.24)
        box(slide, "label", 9.7, y, 2.8, .45, label, 20, color=TEAL, bold=True)
        box(slide, ("input", "output")[i], 9.72, y+.53, 2.87, .6, value, 17,
            mono=True, rtl=False)


def linked_references(frame, spec, urls):
    """Render reviewed Hebrew label groups in source_ids order."""
    groups = [line.partition(": ") for line in spec.content]
    if any(not sep or not labels for _, sep, labels in groups) or (
            sum(len(labels.split(", ")) for _, _, labels in groups) != len(spec.source_ids)):
        raise ValueError("Expected one bibliography label per source ID")
    ids = iter(spec.source_ids)
    for paragraph in frame.paragraphs:
        prefix, labels = paragraph.text.split(": ", 1)
        paragraph.clear()
        paragraph.space_after = Pt(9)
        for i, part in enumerate([prefix + ": ", *re.split("(, )", labels)]):
            run = paragraph.add_run()
            run.text = part
            run.font.name = "Arial"
            run.font.size = Pt(23)
            run.font.bold = i == 0
            # Without a language PowerPoint can detach the colon from its label.
            run._r.get_or_add_rPr().set("lang", "he-IL")
            if i % 2:
                run.hyperlink.address = urls[next(ids)]
    if next(ids, None) is not None:
        raise ValueError("Missing source link")


def add_slide(prs, spec, index, specs, *, reviewed_urls=None):
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    slide._element.cSld.set("name", spec.id)
    cover = getattr(spec, "topic", None) == "title" or spec.type == "divider"
    fill(slide.background, NAVY if cover else PAPER)
    accent, ink = (MINT, WHITE) if cover else (TEAL, NAVY)
    block(slide, 0, 0, W, .09, accent)
    block(slide, .56, 6.78, 12.21, .018, accent)
    block(slide, .56, 6.75, 12.21*index/len(specs), .065, accent)
    box(slide, "page", .56, 6.92, 1.5, .36, f"{index:02} / {len(specs):02}",
        14, color=ink, rtl=False)
    box(slide, "sources", 2.1, 6.92, 8.5, .36, "  ·  ".join(spec.source_ids),
        14, rtl=False, color=ink)
    tag = LABELS.get(getattr(spec, "level", None), "עוזר הקורסים האוניברסיטאי")
    box(slide, "section", 6, .32, 6.77, .4, tag, 16, color=accent, bold=True)
    box(slide, "title", .55, 1.65 if cover else .76, 12.22, 1.88 if cover else .76,
        spec.title, 48 if cover else 32, bold=True, color=ink)
    content = "\n".join(spec.content)
    if cover:
        block(slide, 10.88, 3.65, 1.88, .07, accent)
        box(slide, "content", .6, 3.91, 12.16, 1.65, content, 28, color=ink)
    elif spec.type == "diagram":
        diagram(slide, spec)
    elif spec.type in ("code", "table"):
        # Reserve space for up to four lines without reducing the code font.
        offset = (.7 if len(spec.content) > 3 or len(content) > 170 else
                  .3 if len(spec.content) == 3 else 0)
        box(slide, "content", .56, 1.55, 12.21, .78+offset, content,
            20 if offset else 21, color=MUTED)
        if isinstance(spec, Example):
            large = reviewed_urls and len(spec.code.splitlines()) <= 12
            example(slide, spec, offset, 17 if large else 16)
        else:
            comparison(slide, specs, offset)
    else:
        details = isinstance(spec, (Mechanism, Application))
        block(slide, .56, 2, 12.21, 1.56 if details else 3.77, WHITE)
        block(slide, 12.68, 2, .09, 1.56 if details else 3.77, TEAL)
        body = box(slide, "content", .91, 2.06, 11.42, 1.44 if details else 3.65,
            content, (20 if len(spec.content) > 3 else 25) if details else 28)
        if reviewed_urls and getattr(spec, "topic", None) == "references":
            linked_references(body.text_frame, spec, reviewed_urls)
        if details:
            pairs = ([("ממשק", "   ".join(spec.api)), ("המעבר", spec.transition)]
                     if isinstance(spec, Mechanism) else
                     [("מגבלה", spec.limitation), ("שימוש מתאים", spec.use_case)])
            for i, (label, value) in enumerate(pairs):
                y = 3.9 + i*1.28
                block(slide, 10, y, 2.77, 1.08, PALE)
                box(slide, "label", 10.1, y, 2.43, 1.08, label, 20, bold=True, color=TEAL)
                api = label == "ממשק"
                box(slide, f"detail-{i}", .68, y, 9, 1.08, value, 21,
                    rtl=not api, mono=api)
    notes = slide.notes_slide.notes_text_frame
    notes.text = spec.notes
    for p in notes.paragraphs:
        p._p.get_or_add_pPr().set("rtl", "1")
        p.alignment = PP_ALIGN.RIGHT
    return slide
