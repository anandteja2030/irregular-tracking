"""Combined content for the NEURAL COMMAND IEEE paper."""
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import meta  # noqa: E402
import sec1  # noqa: E402
import sec2  # noqa: E402
import sec3a  # noqa: E402
import sec3b  # noqa: E402
import sec4a  # noqa: E402
import sec4b  # noqa: E402
import sec4c  # noqa: E402
import sec5  # noqa: E402

BLOCKS = list(sec1.BLOCKS + sec2.BLOCKS + sec3a.BLOCKS + sec3b.BLOCKS
          + sec4a.BLOCKS + sec4b.BLOCKS + sec4c.BLOCKS + sec5.BLOCKS)

# Place the wide comparative table after the Research Gap subsection so the
# preceding page fills both columns before the full-width table starts a page.
_ti = next(i for i, b in enumerate(BLOCKS)
           if b[0] == "table" and b[1].get("caption") == "TABLE I")
_tbl = BLOCKS.pop(_ti)
_hi = next(i for i, b in enumerate(BLOCKS)
           if b[0] == "h2" and b[1].startswith("H. Research Gap"))
_j = _hi + 1
while _j < len(BLOCKS) and BLOCKS[_j][0] != "p":
    _j += 1
BLOCKS.insert(_j + 1, _tbl)


def _strings(block):
    kind, val = block
    if kind in ("p", "h1", "h2", "h3"):
        yield val
    elif kind == "eq":
        yield val[0]
    elif kind == "bull":
        yield from val
    elif kind == "table":
        for key in ("caption", "title", "note"):
            if val.get(key):
                yield val[key]
        for h in val["headers"]:
            yield h
        for row in val["rows"]:
            for c in row:
                yield str(c)
    elif kind == "figure":
        yield val["caption"]


# Renumber references in order of first citation (IEEE style).
_order = []
for _b in BLOCKS:
    for _s in _strings(_b):
        for _m in re.finditer(r"\[(\d+)\]", _s):
            _n = int(_m.group(1))
            if _n not in _order:
                _order.append(_n)
assert sorted(_order) == list(range(1, 24)), _order
_map = {old: i + 1 for i, old in enumerate(_order)}


def _remap(s):
    return re.sub(r"\[(\d+)\]", lambda m: "[%d]" % _map[int(m.group(1))], s)


def _remap_block(block):
    kind, val = block
    if kind in ("p", "h1", "h2", "h3"):
        return kind, _remap(val)
    if kind == "bull":
        return kind, [_remap(x) for x in val]
    if kind == "eq":
        return block
    if kind == "figure":
        d = dict(val); d["caption"] = _remap(d["caption"]); return kind, d
    if kind == "table":
        d = dict(val)
        for key in ("caption", "title", "note"):
            if d.get(key):
                d[key] = _remap(d[key])
        d["headers"] = [_remap(h) for h in d["headers"]]
        d["rows"] = [[_remap(str(c)) for c in row] for row in d["rows"]]
        return kind, d
    return block


_ref_i = next(i for i, b in enumerate(BLOCKS) if b[0] == "refs")
_new_refs = [None] * len(_order)
for _item in BLOCKS[_ref_i][1]:
    _old = int(re.match(r"\[(\d+)\]", _item).group(1))
    _body = re.sub(r"^\[\d+\]\s*", "", _item)
    _new_refs[_map[_old] - 1] = "[%d] %s" % (_map[_old], _body)
BLOCKS = [_remap_block(b) if b[0] != "refs" else ("refs", _new_refs) for b in BLOCKS]

# Figure numbers must follow document order. Plots are placed in Sections IV-D
# and IV-G, while the console screenshots are placed later in Section IV-H:
# swap the old 11-20 screenshot captions with the old 21-30 plot captions.
_fig_map = {n: n + 10 for n in range(11, 21)}
_fig_map.update({n: n - 10 for n in range(21, 31)})


def _fig_remap(s):
    def one(m):
        pre, n1, n2 = m.group(1), int(m.group(2)), m.group(3)
        out = pre + str(_fig_map.get(n1, n1))
        if n2:
            out += " and " + str(_fig_map.get(int(n2), int(n2)))
        return out
    return re.sub(r"(Figs?\.\s*)(\d+)(?:\s*(?:and|,)\s*(\d+))?", one, s)


def _fig_block(block):
    kind, val = block
    if kind in ("p", "h1", "h2", "h3"):
        return kind, _fig_remap(val)
    if kind == "bull":
        return kind, [_fig_remap(x) for x in val]
    if kind == "figure":
        d = dict(val); d["caption"] = _fig_remap(d["caption"]); return kind, d
    if kind == "table":
        d = dict(val)
        d["headers"] = [_fig_remap(h) for h in d["headers"]]
        d["rows"] = [[_fig_remap(str(c)) for c in row] for row in d["rows"]]
        return kind, d
    return block


BLOCKS = [_fig_block(b) if b[0] != "refs" else b for b in BLOCKS]


def figures():
    return [b[1] for b in BLOCKS if b[0] == "figure"]


def tables():
    return [b[1] for b in BLOCKS if b[0] == "table"]


if __name__ == "__main__":
    words = 0
    for kind, val in BLOCKS:
        if kind in ("p",):
            words += len(val.split())
        elif kind == "bull":
            words += sum(len(x.split()) for x in val)
        elif kind == "h1" or kind == "h2" or kind == "h3":
            words += len(val.split())
    print("blocks", len(BLOCKS), "figures", len(figures()), "tables", len(tables()), "words", words)
