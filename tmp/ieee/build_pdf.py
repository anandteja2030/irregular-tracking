"""Render the NEURAL COMMAND IEEE paper to PDF in a two-column IEEE layout."""
from __future__ import annotations

import sys
from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_JUSTIFY, TA_LEFT, TA_RIGHT
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfgen import canvas
from reportlab.platypus import Paragraph, Table, TableStyle

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))
import content  # noqa: E402
import meta  # noqa: E402

FIG = ROOT / "NEURAL_COMMAND_IEEE_Figures"
OUT = ROOT / "NEURAL_COMMAND_IEEE_Research_Paper.pdf"

W, H = letter
LM = RM = 48.0
TM = 50.0
BM = 50.0
GAP = 18.0
COLW = (W - LM - RM - GAP) / 2.0
FULLW = W - LM - RM
TOP = H - TM
BOT = BM


def esc(s: str) -> str:
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


ST = {
    "body": ParagraphStyle("body", fontName="Times-Roman", fontSize=9.3, leading=11.7,
                           alignment=TA_JUSTIFY, spaceBefore=0, spaceAfter=4.0),
    "h1": ParagraphStyle("h1", fontName="Times-Bold", fontSize=10.0, leading=12.0,
                         alignment=TA_CENTER, spaceBefore=9, spaceAfter=4),
    "h2": ParagraphStyle("h2", fontName="Times-BoldItalic", fontSize=9.4, leading=11.2,
                         alignment=TA_LEFT, spaceBefore=6, spaceAfter=2),
    "h3": ParagraphStyle("h3", fontName="Times-Italic", fontSize=9.3, leading=11.0,
                         alignment=TA_LEFT, spaceBefore=4, spaceAfter=1.5),
    "eq": ParagraphStyle("eq", fontName="Times-Italic", fontSize=9.4, leading=11.5,
                         alignment=TA_CENTER, spaceBefore=3, spaceAfter=4),
    "cap": ParagraphStyle("cap", fontName="Times-Roman", fontSize=7.7, leading=9.3,
                          alignment=TA_JUSTIFY, spaceBefore=2.5, spaceAfter=7),
    "tcap": ParagraphStyle("tcap", fontName="Times-Roman", fontSize=7.7, leading=9.2,
                           alignment=TA_CENTER, spaceBefore=4, spaceAfter=3),
    "tnote": ParagraphStyle("tnote", fontName="Times-Italic", fontSize=6.6, leading=8.0,
                            alignment=TA_LEFT, spaceBefore=2, spaceAfter=7),
    "abs": ParagraphStyle("abs", fontName="Times-Roman", fontSize=8.8, leading=10.5,
                          alignment=TA_JUSTIFY, spaceAfter=4),
    "kw": ParagraphStyle("kw", fontName="Times-Italic", fontSize=8.8, leading=10.5,
                         alignment=TA_JUSTIFY, spaceAfter=6),
    "bull": ParagraphStyle("bull", fontName="Times-Roman", fontSize=9.1, leading=11.2,
                           alignment=TA_LEFT, leftIndent=10, bulletIndent=0, spaceAfter=1.5),
    "ref": ParagraphStyle("ref", fontName="Times-Roman", fontSize=7.5, leading=9.0,
                          alignment=TA_LEFT, leftIndent=14, firstLineIndent=-14, spaceAfter=2.2),
    "title": ParagraphStyle("title", fontName="Times-Bold", fontSize=20, leading=24,
                            alignment=TA_CENTER),
    "auth": ParagraphStyle("auth", fontName="Times-Roman", fontSize=8.4, leading=10.0,
                           alignment=TA_CENTER),
}


def make_table(spec, width):
    fs = spec.get("fs", 7.0)
    ncol = len(spec["headers"])
    align = spec.get("align", "l" * ncol)
    amap = {"l": TA_LEFT, "c": TA_CENTER, "r": TA_RIGHT}
    ink = colors.HexColor("#111827")
    navy = colors.HexColor("#1F3A5F")

    def cell_style(name, bold, j):
        return ParagraphStyle(
            name, fontName="Times-Bold" if bold else "Times-Roman",
            fontSize=fs, leading=fs + 1.7, alignment=amap[align[j]],
            textColor=ink if not bold else ink,
        )

    data = [[Paragraph(esc(h), cell_style("th%d" % j, True, j))
             for j, h in enumerate(spec["headers"])]]
    cmds = [
        ("LINEABOVE", (0, 0), (-1, 0), 0.9, ink),
        ("LINEBELOW", (0, 0), (-1, 0), 0.55, ink),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 3.0),
        ("RIGHTPADDING", (0, 0), (-1, -1), 3.0),
        ("TOPPADDING", (0, 0), (-1, -1), 2.3),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 2.3),
    ]
    groups = dict(spec.get("groups") or [])
    gstyle = ParagraphStyle("grp", fontName="Times-Bold", fontSize=fs - 0.4,
                            leading=fs + 1.2, alignment=TA_LEFT, textColor=navy)
    for i, row in enumerate(spec["rows"]):
        if i in groups:
            ridx = len(data)
            data.append([Paragraph(esc(groups[i]), gstyle)] + [""] * (ncol - 1))
            cmds += [
                ("SPAN", (0, ridx), (-1, ridx)),
                ("BACKGROUND", (0, ridx), (-1, ridx), colors.HexColor("#F3F4F6")),
                ("TOPPADDING", (0, ridx), (-1, ridx), 3.4),
                ("BOTTOMPADDING", (0, ridx), (-1, ridx), 1.4),
            ]
        data.append([Paragraph(esc(str(c)), cell_style("td%d" % j, False, j))
                     for j, c in enumerate(row)])
    last = len(data) - 1
    cmds.append(("LINEBELOW", (0, last), (-1, last), 0.9, ink))
    t = Table(data, colWidths=[width * f for f in spec["widths"]], repeatRows=1)
    t.setStyle(TableStyle(cmds))
    return t


class Builder:
    def __init__(self):
        self.c = canvas.Canvas(str(OUT), pagesize=letter)
        self.c.setTitle(meta.TITLE)
        self.c.setAuthor("; ".join(a["name"] for a in meta.AUTHORS))
        self.c.setSubject("IEEE conference paper - NEURAL COMMAND")
        self.page = 1
        self.col_top = TOP
        self.y = TOP
        self.col = 0
        self.eq_no = 0
        self.pending = []
        self._footer()

    # ------------------------------------------------------------ page state
    def _footer(self):
        self.c.setFont("Times-Roman", 9)
        self.c.drawCentredString(W / 2, 30, str(self.page))

    def _x(self):
        return LM + self.col * (COLW + GAP)

    def advance(self):
        if self.col == 0:
            self.col = 1
            self.y = self.col_top
        else:
            self.c.showPage()
            self.page += 1
            self._footer()
            self.col = 0
            self.col_top = TOP
            self.y = TOP
        self._place_pending_at_top()

    def new_page_force(self):
        self.c.showPage()
        self.page += 1
        self._footer()
        self.col = 0
        self.col_top = TOP
        self.y = TOP
        self._place_pending_at_top()

    # ------------------------------------------------------------ float queue
    def _fig_dims(self, spec):
        from PIL import Image as PILImage
        path = FIG / spec["file"]
        with PILImage.open(path) as im:
            iw, ih = im.size
        full = bool(spec.get("full"))
        maxw = FULLW if full else COLW
        width = min(spec.get("width", 3.15) * 72.0, maxw)
        height = width * ih / iw
        cap = Paragraph(esc(spec["caption"]), ST["cap"])
        cw, ch = cap.wrap(FULLW if full else COLW, 200)
        extra = ch + ST["cap"].spaceBefore + ST["cap"].spaceAfter + 3
        return full, height, extra

    def _fig_fits(self, spec):
        full, height, extra = self._fig_dims(spec)
        need = height + extra
        if full:
            return (self.col == 0 and abs(self.y - TOP) < 1.0
                    and abs(self.col_top - TOP) < 1.0 and need <= TOP - BOT)
        if self.y - need >= BOT:
            return True
        if abs(self.y - self.col_top) < 1.0:
            return (self.col_top - BOT) >= 0.88 * need
        return False

    def _table_fits(self, spec, full):
        width = FULLW if full else COLW
        t = make_table(spec, width)
        tw, th = t.wrap(width, 10000)
        cap_text = "<b>%s</b><br/>%s" % (esc(spec["caption"]), esc(spec["title"]))
        cap = Paragraph(cap_text, ST["tcap"])
        cw, ch = cap.wrap(width, 200)
        note = Paragraph(esc(spec.get("note", "")), ST["tnote"]) if spec.get("note") else None
        nw, nh = note.wrap(width, 100) if note is not None else (0, 0)
        need = ch + ST["tcap"].spaceBefore + ST["tcap"].spaceAfter + th + nh + ST["tnote"].spaceAfter
        if full:
            return (self.col == 0 and abs(self.y - TOP) < 1.0 and need <= TOP - BOT)
        if self.y - need >= BOT:
            return True
        if abs(self.y - self.col_top) < 1.0:
            return True              # place_table can split rows if needed
        return False

    def _place_pending_at_top(self):
        while self.pending:
            item = self.pending[0]
            if item[0] == "figure":
                if not self._fig_fits(item[1]):
                    break
                self.pending.pop(0)
                self.place_figure(item[1])
            else:
                _, spec, full = item
                if not self._table_fits(spec, full):
                    break
                self.pending.pop(0)
                self.place_table(spec, full)

    def flush_pending(self):
        guard = 0
        while self.pending and guard < 300:
            guard += 1
            before = len(self.pending)
            self._place_pending_at_top()
            if len(self.pending) < before:
                continue
            head = self.pending[0]
            is_full = (head[0] == "figure" and head[1].get("full")) or (head[0] == "table" and head[2])
            if is_full:
                self.new_page_force()
            else:
                if abs(self.y - self.col_top) > 1.0 or self.col == 0:
                    self.advance()
                else:
                    self.advance()
            if len(self.pending) == before and guard > 20:
                # Safety: place the head item directly.
                item = self.pending.pop(0)
                if item[0] == "figure":
                    self.place_figure(item[1])
                else:
                    self.place_table(item[1], item[2])

    # ------------------------------------------------------------ header
    def header(self):
        c = self.c
        p = Paragraph(esc(meta.TITLE), ST["title"])
        w, h = p.wrap(FULLW, 200)
        y = TOP - h
        p.drawOn(c, LM, y)
        y -= 10

        cells = []
        for a in meta.AUTHORS:
            lines = ["<b>%s</b>" % esc(a["name"])]
            if a.get("role"):
                lines.append("<i>%s, %s</i>" % (esc(a["role"]), esc(a["dept"])))
            else:
                lines.append("<i>%s</i>" % esc(a["dept"]))
            lines.append("<i>%s</i>" % esc(a["org"]))
            lines.append("<i>%s</i>" % esc(a["place"]))
            if a.get("extra"):
                lines.append(esc(a["extra"]))
            lines.append(esc(a["email"]))
            cells.append(Paragraph("<br/>".join(lines), ST["auth"]))
        grid = Table([[cells[0], cells[1]], [cells[2], cells[3]]],
                     colWidths=[FULLW / 2.0, FULLW / 2.0])
        grid.setStyle(TableStyle([
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("LEFTPADDING", (0, 0), (-1, -1), 4),
            ("RIGHTPADDING", (0, 0), (-1, -1), 4),
            ("TOPPADDING", (0, 0), (-1, -1), 1),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ]))
        gw, gh = grid.wrap(FULLW, 200)
        y -= gh
        grid.drawOn(c, LM, y)
        self.col_top = y - 12
        self.y = self.col_top
        self.col = 0

    # ------------------------------------------------------------ primitives
    def _draw_para_at(self, par, x, y_top, width):
        w, h = par.wrap(width, 10000)
        par.drawOn(self.c, x, y_top - h)
        return h

    def place_par(self, text, style, bullet=False, keep_min=0):
        par = Paragraph(text, style, bulletText=("\u2022" if bullet else None))
        if keep_min and self.y - keep_min < BOT:
            self.advance()
        first = True
        pending = [par]
        while pending:
            par = pending.pop(0)
            avail = self.y - BOT
            if avail < 12:
                self.advance()
                pending.insert(0, par)
                continue
            if first and style.spaceBefore:
                if self.y - style.spaceBefore - BOT < 14:
                    self.advance()
                self.y -= style.spaceBefore
                avail = self.y - BOT
            w, h = par.wrap(COLW, avail)
            if h <= avail + 0.5:
                par.drawOn(self.c, self._x(), self.y - h)
                self.y -= h
                if not pending:
                    self.y -= style.spaceAfter
                first = False
                continue
            # split across the column
            parts = par.split(COLW, max(avail, 1))
            if len(parts) > 1 and style.name == "ref":
                # Never split a bibliographic entry across columns.
                self.advance()
                pending.insert(0, par)
                continue
            if len(parts) > 1:
                first_h = parts[0].wrap(COLW, 10000)[1]
                last_h = parts[-1].wrap(COLW, 10000)[1]
                min_lines = 1.8 * style.leading
                if first_h < min_lines or last_h < min_lines:
                    # Avoid a one-line orphan or widow at the column boundary.
                    self.advance()
                    pending.insert(0, par)
                    continue
                first_part = parts[0]
                fw, fh = first_part.wrap(COLW, avail)
                first_part.drawOn(self.c, self._x(), self.y - fh)
                self.y = BOT
                self.advance()
                pending = list(parts[1:]) + pending
                first = False
            else:
                self.advance()
                pending.insert(0, par)

    def place_eq(self, eq_text):
        self.eq_no += 1
        par = Paragraph(esc(eq_text), ST["eq"])
        w, h = par.wrap(COLW - 26, 100)
        need = h + ST["eq"].spaceBefore + ST["eq"].spaceAfter
        if self.y - need < BOT:
            self.advance()
            w, h = par.wrap(COLW - 26, 100)
        self.y -= ST["eq"].spaceBefore
        par.drawOn(self.c, self._x() + (COLW - 26 - w) / 2.0, self.y - h)
        self.c.setFont("Times-Roman", 9)
        self.c.drawRightString(self._x() + COLW, self.y - h + 1, "(%d)" % self.eq_no)
        self.y -= h + ST["eq"].spaceAfter

    def place_figure(self, spec):
        path = FIG / spec["file"]
        full = bool(spec.get("full"))
        from PIL import Image as PILImage
        with PILImage.open(path) as im:
            iw, ih = im.size
        maxw = FULLW if full else COLW
        width = min(spec.get("width", 3.15) * 72.0, maxw)
        height = width * ih / iw
        cap = Paragraph(esc(spec["caption"]), ST["cap"])
        capw = FULLW if full else COLW
        cw, ch = cap.wrap(capw, 200)
        extra = ch + ST["cap"].spaceBefore + ST["cap"].spaceAfter + 3
        need = height + extra

        if full:
            at_top = (self.col == 0 and abs(self.y - TOP) < 1.0)
            if not at_top:
                self.new_page_force()
            maxh = (self.col_top - BOT) - extra
            if height > maxh:
                scale = maxh / height
                width *= scale
                height *= scale
            x = LM + (FULLW - width) / 2.0
            self.c.drawImage(str(path), x, self.y - height, width=width, height=height,
                             preserveAspectRatio=True, mask="auto")
            self.y -= height + ST["cap"].spaceBefore
            cw, ch = cap.wrap(FULLW, 200)
            cap.drawOn(self.c, LM, self.y - ch)
            self.y -= ch + ST["cap"].spaceAfter
            self.col = 0
            self.col_top = self.y
            return

        if need > self.col_top - BOT:
            maxh = self.col_top - BOT - extra
            if maxh > 80:
                scale = maxh / height
                width *= scale
                height *= scale
                need = height + extra
        if self.y - need < BOT:
            self.advance()
        x = self._x() + (COLW - width) / 2.0
        self.c.drawImage(str(path), x, self.y - height, width=width, height=height,
                         preserveAspectRatio=True, mask="auto")
        self.y -= height + ST["cap"].spaceBefore
        cw, ch = cap.wrap(COLW, 200)
        cap.drawOn(self.c, self._x(), self.y - ch)
        self.y -= ch + ST["cap"].spaceAfter

    def place_table(self, spec, full):
        width = FULLW if full else COLW
        t = make_table(spec, width)
        tw, th = t.wrap(width, 10000)
        cap_text = "<b>%s</b><br/>%s" % (esc(spec["caption"]), esc(spec["title"]))
        cap = Paragraph(cap_text, ST["tcap"])
        cw, ch = cap.wrap(width, 200)
        note = Paragraph(esc(spec.get("note", "")), ST["tnote"]) if spec.get("note") else None
        nw, nh = (0, 0)
        if note is not None:
            nw, nh = note.wrap(width, 100)
        need = ch + ST["tcap"].spaceBefore + ST["tcap"].spaceAfter + th + nh + ST["tnote"].spaceAfter

        if full:
            at_top = (self.col == 0 and abs(self.y - TOP) < 1.0)
            if not at_top:
                self.new_page_force()
            # if the table is still too tall, fall back to column layout? keep full width scaling font
            x = LM
            self.y -= ST["tcap"].spaceBefore
            cap.wrap(width, 200)[0]
            cw, ch = cap.wrap(width, 200)
            cap.drawOn(self.c, x, self.y - ch)
            self.y -= ch + ST["tcap"].spaceAfter
            t.wrap(width, 10000)
            t.drawOn(self.c, x, self.y - th)
            self.y -= th
            if note is not None:
                self.y -= ST["tnote"].spaceBefore
                nw, nh = note.wrap(width, 100)
                note.drawOn(self.c, x, self.y - nh)
                self.y -= nh + ST["tnote"].spaceAfter
            self.y -= 4
            self.col = 0
            self.col_top = self.y
            return

        if self.y - need < BOT:
            self.advance()
        while self.y - need < BOT and self.col_top - BOT < need:
            # table taller than a full column: split rows
            parts = t.split(width, max(self.y - BOT - ch - 12, 40))
            if len(parts) <= 1:
                break
            first, rest = parts[0], parts[1]
            fw, fh = first.wrap(width, 10000)
            cw, ch2 = cap.wrap(width, 200)
            cap.drawOn(self.c, self._x(), self.y - ch2)
            self.y -= ch2 + ST["tcap"].spaceAfter
            first.drawOn(self.c, self._x(), self.y - fh)
            self.y -= fh
            self.advance()
            t = rest
            tw, th = t.wrap(width, 10000)
            cap = Paragraph("", ST["tcap"])
            ch = 0
            need = th + (nh if note is not None else 0) + 4
            if self.y - need < BOT and self.col_top - BOT >= need:
                self.advance()
        x = self._x()
        cap.drawOn(self.c, x, self.y - ch)
        self.y -= ch + ST["tcap"].spaceAfter
        t.drawOn(self.c, x, self.y - th)
        self.y -= th
        if note is not None:
            self.y -= ST["tnote"].spaceBefore
            note.drawOn(self.c, x, self.y - nh)
            self.y -= nh + ST["tnote"].spaceAfter
        self.y -= 3

    # ------------------------------------------------------------ blocks
    def build(self):
        self.header()
        self.place_par("<b><i>Abstract</i></b>--" + esc(meta.ABSTRACT), ST["abs"])
        self.place_par("<b><i>Keywords</i></b>--" + esc(meta.KEYWORDS), ST["kw"])
        full_tables = {"TABLE I", "TABLE VII"}
        for kind, val in content.BLOCKS:
            if kind not in ("figure", "table") and self.pending:
                self._place_pending_at_top()
            if kind == "h1":
                if val.strip() == "REFERENCES":
                    self.flush_pending()
                    self.place_par(esc(val), ST["h1"], keep_min=95)
                else:
                    self.place_par(esc(val), ST["h1"], keep_min=58)
            elif kind == "h2":
                self.place_par(esc(val), ST["h2"], keep_min=62)
            elif kind == "h3":
                self.place_par(esc(val), ST["h3"], keep_min=48)
            elif kind == "p":
                self.place_par(esc(val), ST["body"])
            elif kind == "bull":
                for item in val:
                    self.place_par(esc(item), ST["bull"], bullet=True)
                self.y -= 4
            elif kind == "eq":
                self.place_eq(val[0])
            elif kind == "figure":
                self.pending.append(("figure", val))
                self._place_pending_at_top()
            elif kind == "table":
                full = val["caption"] in full_tables
                self.pending.append(("table", val, full))
                self._place_pending_at_top()
            elif kind == "refs":
                for ref in val:
                    self.place_par(esc(ref), ST["ref"])
            else:
                raise ValueError(kind)
        self.flush_pending()
        self.c.showPage()
        self.c.save()
        print("wrote", OUT.relative_to(ROOT), "pages", self.page, "equations", self.eq_no)


if __name__ == "__main__":
    Builder().build()
