"""Edit an existing .pptx in place: replace paragraph text, keep all formatting.

The point is to preserve the user's original template exactly -- every colour,
fill, font, image, background and shape position stays as it is; only the words
change. Nothing is rebuilt.

Usage:
    python3 fill_template.py SOURCE.pptx --report
        Print every paragraph of every slide (slide index, shape, text) so a
        mapping can be written against real strings.

    python3 fill_template.py SOURCE.pptx OUT.pptx --map mapping.json [--dry-run]
        Apply the mapping. mapping.json is a JSON list of entries:
            {"slide": 2, "old": "exact paragraph text", "new": "replacement"}
        "slide" may be null to allow any slide. Matching is done per paragraph
        after whitespace normalisation; "contains": true switches to substring
        matching (useful for long paragraphs).

        Replacement strategy, in order:
          1. if the old text sits inside one run -> replace inside that run, so
             every other run keeps its own formatting;
          2. otherwise -> put the new text in the first run of the paragraph and
             clear the rest, keeping the paragraph's first-run formatting.
"""
import argparse
import json
import re
import sys

from pptx import Presentation
from pptx.enum.shapes import MSO_SHAPE_TYPE


def iter_text_frames(shapes, path=""):
    """Yield (shape_path, text_frame) for text boxes, tables and group children."""
    for sh in shapes:
        here = f"{path}/{sh.shape_id}:{sh.shape_type}"
        if sh.shape_type == MSO_SHAPE_TYPE.GROUP:
            yield from iter_text_frames(sh.shapes, here)
            continue
        if getattr(sh, "has_table", False) and sh.has_table:
            for r, row in enumerate(sh.table.rows):
                for c, cell in enumerate(row.cells):
                    yield f"{here}[{r},{c}]", cell.text_frame
            continue
        if sh.has_text_frame:
            yield here, sh.text_frame


def norm(s):
    return re.sub(r"\s+", " ", s).strip()


def report(prs):
    for i, slide in enumerate(prs.slides, start=1):
        print(f"### Slide {i}")
        for path, tf in iter_text_frames(slide.shapes):
            for par in tf.paragraphs:
                txt = par.text
                if txt.strip():
                    print(f"  [{path}] runs={len(par.runs)} :: {txt!r}")
    print(f"\nslides: {len(prs.slides)}")


def apply_paragraph(par, old, new, contains):
    """Replace a paragraph's text, keeping the paragraph's own formatting."""
    runs = par.runs
    if not runs:
        return False

    if contains:
        # substring mode: replace inside whichever run holds it
        for r in runs:
            if old in r.text:
                r.text = r.text.replace(old, new, 1)
                return True
        return False

    if norm(par.text) != norm(old):
        return False

    # exact paragraph: keep the first run (and therefore its font, size,
    # colour, spacing), drop the rest so no stale fragments remain
    runs[0].text = new
    for r in runs[1:]:
        r.text = ""
    return True


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("source")
    ap.add_argument("out", nargs="?")
    ap.add_argument("--report", action="store_true")
    ap.add_argument("--map")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    prs = Presentation(args.source)
    if args.report:
        report(prs)
        return

    with open(args.map, encoding="utf-8") as fh:
        entries = json.load(fh)

    hits = [0] * len(entries)
    for si, slide in enumerate(prs.slides, start=1):
        for _path, tf in iter_text_frames(slide.shapes):
            for par in tf.paragraphs:
                for ei, e in enumerate(entries):
                    if e.get("slide") not in (None, si):
                        continue
                    if apply_paragraph(par, e["old"], e["new"], e.get("contains", False)):
                        hits[ei] += 1

    missing = [(i, e["old"][:70]) for i, e in enumerate(entries) if hits[i] == 0]
    for i, e in enumerate(entries):
        print(f"  {'OK ' if hits[i] else 'MISS'} x{hits[i]} :: {e['old'][:70]!r}")
    if missing:
        print(f"\nWARNING: {len(missing)} mapping entries matched nothing", file=sys.stderr)

    if args.dry_run:
        return
    prs.save(args.out)
    print(f"\nsaved {args.out} (slides={len(prs.slides)})")


if __name__ == "__main__":
    main()
