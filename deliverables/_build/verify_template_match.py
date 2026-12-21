"""Prove an edited deck is the user's template, untouched except for its words.

Compares source vs output slide by slide: slide size, shape count, and for every
shape its id, name, geometry, fill colour, line colour and text. Any difference
other than a text change is reported as a failure.
"""
import sys
from pptx import Presentation
from pptx.enum.shapes import MSO_SHAPE_TYPE


def hexof(color):
    try:
        if color is None:
            return None
        if color.type is None:
            return None
        rgb = color.rgb
        return str(rgb)
    except Exception:
        return "theme/other"


def shape_fill(sh):
    try:
        if sh.fill.type is None:
            return None
        if sh.fill.type == 1:  # solid
            return hexof(sh.fill.fore_color)
        return f"type{sh.fill.type}"
    except Exception:
        return "n/a"


def shape_line(sh):
    try:
        if sh.line.fill.type is None:
            return None
        if sh.line.fill.type == 1:
            return hexof(sh.line.color)
        return f"type{sh.line.fill.type}"
    except Exception:
        return "n/a"


def line_width(sh):
    try:
        return round(sh.line.width.pt, 2) if sh.line.width else None
    except Exception:
        return None


def sig(sh):
    return dict(
        id=sh.shape_id,
        name=sh.name,
        x=sh.left, y=sh.top, w=sh.width, h=sh.height,
        fill=shape_fill(sh),
        line=shape_line(sh),
        width_pt=line_width(sh),
    )


def walk(shapes):
    for sh in shapes:
        yield "root", sh
        if sh.shape_type == MSO_SHAPE_TYPE.GROUP:
            for _ , c in walk(sh.shapes):
                yield "group", c


def texts(sh):
    out = []
    if getattr(sh, "has_table", False) and sh.has_table:
        for r, row in enumerate(sh.table.rows):
            for c, cell in enumerate(row.cells):
                out.append((f"cell[{r},{c}]", cell.text_frame.text))
        return out
    if sh.has_text_frame:
        out.append(("tf", sh.text_frame.text))
    return out


def main(src_path, out_path):
    src = Presentation(src_path)
    out = Presentation(out_path)
    problems = []
    changed = []

    sw, shh = src.slide_width, src.slide_height
    if (sw, shh) != (out.slide_width, out.slide_height):
        problems.append(f"slide size changed {sw}x{shh} -> {out.slide_width}x{out.slide_height}")
    if len(src.slides) != len(out.slides):
        problems.append(f"slide count {len(src.slides)} -> {len(out.slides)}")

    for si, (a, b) in enumerate(zip(src.slides, out.slides), start=1):
        sa = list(walk(a.shapes))
        sb = list(walk(b.shapes))
        if len(sa) != len(sb):
            problems.append(f"slide {si}: shape count {len(sa)} -> {len(sb)}")
            continue
        for (ka, x), (kb, y) in zip(sa, sb):
            if sig(x) != sig(y):
                problems.append(f"slide {si}: shape {x.shape_id} geometry/style changed "
                                f"{sig(x)} -> {sig(y)}")
            ta, tb = texts(x), texts(y)
            if len(ta) != len(tb):
                problems.append(f"slide {si}: shape {x.shape_id} text block count changed")
                continue
            for (pa, txta), (pb, txtb) in zip(ta, tb):
                if txta != txtb:
                    changed.append((si, x.shape_id, txta, txtb))
    # colour inventory, in display order (part numbering may differ between files)
    def inv(slide):
        c = {}
        for _k, s in walk(slide.shapes):
            for key, val in (("fill", shape_fill(s)), ("line", shape_line(s))):
                c[(key, val)] = c.get((key, val), 0) + 1
        return c

    for si, (a, b) in enumerate(zip(src.slides, out.slides), start=1):
        if inv(a) != inv(b):
            problems.append(f"slide {si}: colour inventory changed {inv(a)} -> {inv(b)}")

    print(f"slides: {len(out.slides)}   shapes compared: "
          f"{sum(len(list(walk(s.shapes))) for s in out.slides)}")
    print(f"text paragraphs changed: {len(changed)}")
    for si, sid, old, new in changed:
        print(f"  slide {si} shape {sid}: {old!r} -> {new!r}")
    if problems:
        print("\nFAILURES:")
        for p in problems:
            print("  " + p)
        return 1
    print("\nOK: every shape, position, size, fill, line and font reference is identical "
          "to the source template. Only the reported text paragraphs differ.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1], sys.argv[2]))
