"""Build the editable two-column IEEE Word paper from the same content model."""
from __future__ import annotations

import sys
from pathlib import Path

from docx import Document
from docx.enum.section import WD_SECTION
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_TAB_ALIGNMENT
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt, RGBColor

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))
import content  # noqa: E402
import meta  # noqa: E402

FIG = ROOT / "NEURAL_COMMAND_IEEE_Figures"
OUT = ROOT / "NEURAL_COMMAND_IEEE_Research_Paper.docx"
FONT = "Times New Roman"
COLW = 3.45  # inches, two-column body
FULLW = 7.10


def set_columns(section, num, space_twips=288):
    sectPr = section._sectPr
    for old in sectPr.findall(qn("w:cols")):
        sectPr.remove(old)
    cols = OxmlElement("w:cols")
    cols.set(qn("w:num"), str(num))
    cols.set(qn("w:space"), str(space_twips))
    sectPr.append(cols)


def shade(cell, hex_fill):
    tcPr = cell._tc.get_or_add_tcPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), hex_fill)
    tcPr.append(shd)


def set_cell_margins(table, top=20, bottom=20, left=35, right=35):
    tblPr = table._tbl.tblPr
    mar = OxmlElement("w:tblCellMar")
    for tag, val in (("top", top), ("left", left), ("bottom", bottom), ("right", right)):
        e = OxmlElement("w:" + tag)
        e.set(qn("w:w"), str(val))
        e.set(qn("w:type"), "dxa")
        mar.append(e)
    tblPr.append(mar)


def fixed_layout(table):
    tblPr = table._tbl.tblPr
    layout = OxmlElement("w:tblLayout")
    layout.set(qn("w:type"), "fixed")
    tblPr.append(layout)


def repeat_header(row):
    trPr = row._tr.get_or_add_trPr()
    h = OxmlElement("w:tblHeader")
    h.set(qn("w:val"), "true")
    trPr.append(h)


def set_table_borders(table):
    tblPr = table._tbl.tblPr
    for old in tblPr.findall(qn("w:tblBorders")):
        tblPr.remove(old)
    borders = OxmlElement("w:tblBorders")
    for tag in ("top", "left", "bottom", "right", "insideH", "insideV"):
        e = OxmlElement("w:" + tag)
        if tag in ("top", "bottom"):
            e.set(qn("w:val"), "single")
            e.set(qn("w:sz"), "8")
            e.set(qn("w:space"), "0")
            e.set(qn("w:color"), "111827")
        else:
            e.set(qn("w:val"), "nil")
        borders.append(e)
    tblPr.append(borders)


def cell_bottom_border(cell, sz="4"):
    tcPr = cell._tc.get_or_add_tcPr()
    tcB = OxmlElement("w:tcBorders")
    b = OxmlElement("w:bottom")
    b.set(qn("w:val"), "single")
    b.set(qn("w:sz"), sz)
    b.set(qn("w:space"), "0")
    b.set(qn("w:color"), "111827")
    tcB.append(b)
    tcPr.append(tcB)


def no_split(row):
    trPr = row._tr.get_or_add_trPr()
    trPr.append(OxmlElement("w:cantSplit"))


def set_table_width(table, width_in):
    tblPr = table._tbl.tblPr
    for old in tblPr.findall(qn("w:tblW")):
        tblPr.remove(old)
    w = OxmlElement("w:tblW")
    w.set(qn("w:w"), str(int(width_in * 1440)))
    w.set(qn("w:type"), "dxa")
    tblPr.append(w)


def add_field(paragraph, instr):
    run = paragraph.add_run()
    f1 = OxmlElement("w:fldChar"); f1.set(qn("w:fldCharType"), "begin")
    it = OxmlElement("w:instrText"); it.set(qn("xml:space"), "preserve"); it.text = " %s " % instr
    f2 = OxmlElement("w:fldChar"); f2.set(qn("w:fldCharType"), "separate")
    t = OxmlElement("w:t"); t.text = "1"
    f3 = OxmlElement("w:fldChar"); f3.set(qn("w:fldCharType"), "end")
    run._r.append(f1); run._r.append(it); run._r.append(f2); run._r.append(t); run._r.append(f3)


class Doc:
    def __init__(self):
        self.d = Document()
        sec = self.d.sections[0]
        sec.page_width = Inches(8.5); sec.page_height = Inches(11)
        sec.left_margin = sec.right_margin = Inches(0.65)
        sec.top_margin = sec.bottom_margin = Inches(0.70)
        set_columns(sec, 1)
        st = self.d.styles["Normal"]
        st.font.name = FONT
        st.font.size = Pt(9.5)
        st.paragraph_format.space_after = Pt(3)
        st.paragraph_format.line_spacing = 1.0
        rpr = st.element.get_or_add_rPr()
        rfonts = rpr.find(qn("w:rFonts"))
        if rfonts is None:
            rfonts = OxmlElement("w:rFonts"); rpr.append(rfonts)
        for a in ("w:ascii", "w:hAnsi", "w:cs"):
            rfonts.set(qn(a), FONT)
        # page number footer
        fp = sec.footer.paragraphs[0]
        fp.alignment = WD_ALIGN_PARAGRAPH.CENTER
        add_field(fp, "PAGE")
        self.eq_no = 0
        self.in_full = False

    def para(self, text="", size=9.5, bold=False, italic=False, align="justify",
             before=0, after=3, indent=None, hanging=None, keep_next=False):
        p = self.d.add_paragraph()
        pf = p.paragraph_format
        pf.alignment = {"justify": WD_ALIGN_PARAGRAPH.JUSTIFY,
                        "center": WD_ALIGN_PARAGRAPH.CENTER,
                        "left": WD_ALIGN_PARAGRAPH.LEFT}[align]
        pf.space_before = Pt(before); pf.space_after = Pt(after)
        pf.line_spacing = 1.0
        if indent is not None:
            pf.left_indent = Inches(indent)
        if hanging is not None:
            pf.first_line_indent = Inches(-hanging)
        pf.keep_with_next = keep_next
        if text:
            r = p.add_run(text)
            r.font.name = FONT; r.font.size = Pt(size)
            r.bold = bold; r.italic = italic
        return p

    def title_block(self):
        self.para(meta.TITLE, size=20, bold=True, align="center", after=10)
        grid = self.d.add_table(rows=2, cols=2)
        grid.alignment = WD_TABLE_ALIGNMENT.CENTER
        grid.autofit = False
        for i, a in enumerate(meta.AUTHORS):
            cell = grid.cell(i // 2, i % 2)
            cell.width = Inches(FULLW / 2)
            p = cell.paragraphs[0]
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER
            p.paragraph_format.space_after = Pt(1)
            lines = [(a["name"], True, False)]
            if a.get("role"):
                lines.append((f'{a["role"]}, {a["dept"]}', False, True))
            else:
                lines.append((a["dept"], False, True))
            lines.append((a["org"], False, True))
            lines.append((a["place"], False, True))
            if a.get("extra"):
                lines.append((a["extra"], False, False))
            lines.append((a["email"], False, False))
            for j, (txt, b, it) in enumerate(lines):
                if j:
                    p.add_run().add_break()
                r = p.add_run(txt)
                r.font.name = FONT; r.font.size = Pt(8.4); r.bold = b; r.italic = it
            p.paragraph_format.space_after = Pt(5)

    def new_section(self, cols):
        sec = self.d.add_section(WD_SECTION.CONTINUOUS)
        sec.left_margin = sec.right_margin = Inches(0.65)
        sec.top_margin = sec.bottom_margin = Inches(0.70)
        set_columns(sec, cols)
        self.in_full = (cols == 1)

    def abstract(self):
        p = self.d.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
        p.paragraph_format.space_after = Pt(4)
        r = p.add_run("Abstract—"); r.bold = True; r.italic = True; r.font.size = Pt(8.7); r.font.name = FONT
        r = p.add_run(meta.ABSTRACT); r.font.size = Pt(8.7); r.font.name = FONT
        p = self.d.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
        p.paragraph_format.space_after = Pt(6)
        r = p.add_run("Keywords—"); r.bold = True; r.italic = True; r.font.size = Pt(8.7); r.font.name = FONT
        r = p.add_run(meta.KEYWORDS); r.italic = True; r.font.size = Pt(8.7); r.font.name = FONT

    def h1(self, text):
        self.para(text, size=10, bold=True, align="center", before=9, after=4, keep_next=True)

    def h2(self, text):
        self.para(text, size=9.5, bold=True, italic=True, align="left", before=6, after=2, keep_next=True)

    def h3(self, text):
        self.para(text, size=9.3, italic=True, align="left", before=4, after=1.5, keep_next=True)

    def body(self, text):
        self.para(text, size=9.5, align="justify", after=3.5)

    def bullet(self, text):
        p = self.para(text, size=9.1, align="left", after=1.5, indent=0.18)
        p.paragraph_format.first_line_indent = Inches(-0.14)
        # add a bullet glyph as first run
        r = p.runs[0] if p.runs else p.add_run("")
        r.text = "\u2022  " + r.text

    def equation(self, text):
        self.eq_no += 1
        p = self.d.add_paragraph()
        pf = p.paragraph_format
        pf.alignment = WD_ALIGN_PARAGRAPH.LEFT
        pf.space_before = Pt(3); pf.space_after = Pt(4)
        pf.tab_stops.add_tab_stop(Inches(1.70), WD_TAB_ALIGNMENT.CENTER)
        pf.tab_stops.add_tab_stop(Inches(3.40), WD_TAB_ALIGNMENT.RIGHT)
        r = p.add_run("\t" + text + "\t(%d)" % self.eq_no)
        r.italic = True; r.font.size = Pt(9.5); r.font.name = FONT

    def figure(self, spec):
        path = FIG / spec["file"]
        p = self.d.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p.paragraph_format.space_before = Pt(4)
        p.paragraph_format.space_after = Pt(2)
        p.paragraph_format.keep_with_next = True
        run = p.add_run()
        max_w = FULLW if spec.get("full") else min(spec.get("width", 3.15), COLW)
        run.add_picture(str(path), width=Inches(min(spec.get("width", 3.15), max_w)))
        self.para(spec["caption"], size=7.7, align="justify", after=7)

    def table(self, spec, full):
        self.para(spec["caption"], size=7.7, bold=True, align="center", before=4, after=0, keep_next=True)
        self.para(spec["title"], size=7.4, align="center", before=0, after=3, keep_next=True)
        width = FULLW if full else COLW
        fs = spec.get("fs", 7.0)
        headers = spec["headers"]; rows = spec["rows"]
        ncol = len(headers)
        align = spec.get("align", "l" * ncol)
        amap = {"l": WD_ALIGN_PARAGRAPH.LEFT, "c": WD_ALIGN_PARAGRAPH.CENTER,
                "r": WD_ALIGN_PARAGRAPH.RIGHT}
        t = self.d.add_table(rows=1, cols=ncol)
        t.alignment = WD_TABLE_ALIGNMENT.CENTER
        t.autofit = False
        fixed_layout(t)
        set_table_width(t, width)
        set_cell_margins(t, top=42, bottom=42, left=66, right=66)
        set_table_borders(t)
        widths = [Inches(width * f) for f in spec["widths"]]
        for j, h in enumerate(headers):
            cell = t.rows[0].cells[j]
            cell.width = widths[j]
            p = cell.paragraphs[0]
            p.alignment = amap[align[j]]
            p.paragraph_format.space_after = Pt(0)
            p.paragraph_format.space_before = Pt(0)
            p.paragraph_format.line_spacing = 1.0
            r = p.add_run(h); r.bold = True; r.font.size = Pt(fs); r.font.name = FONT
            cell_bottom_border(cell)
        no_split(t.rows[0])
        repeat_header(t.rows[0])
        groups = dict(spec.get("groups") or [])
        for i, row in enumerate(rows):
            if i in groups:
                gr = t.add_row()
                merged = gr.cells[0].merge(gr.cells[ncol - 1])
                p = merged.paragraphs[0]
                p.alignment = WD_ALIGN_PARAGRAPH.LEFT
                p.paragraph_format.space_before = Pt(1.5)
                p.paragraph_format.space_after = Pt(0)
                p.paragraph_format.line_spacing = 1.0
                r = p.add_run(groups[i]); r.bold = True; r.font.size = Pt(fs - 0.4)
                r.font.name = FONT; r.font.color.rgb = RGBColor(0x1F, 0x3A, 0x5F)
                shade(merged, "F3F4F6")
                no_split(gr)
            cells = t.add_row().cells
            for j, val in enumerate(row):
                cells[j].width = widths[j]
                p = cells[j].paragraphs[0]
                p.alignment = amap[align[j]]
                p.paragraph_format.space_after = Pt(0)
                p.paragraph_format.space_before = Pt(0)
                p.paragraph_format.line_spacing = 1.0
                r = p.add_run(str(val)); r.font.size = Pt(fs); r.font.name = FONT
            no_split(t.rows[-1])
        if spec.get("note"):
            self.para(spec["note"], size=6.4, italic=True, align="left", before=2.5, after=7)
        else:
            self.para("", size=2, after=2)

    def refs(self, items):
        for item in items:
            self.para(item, size=7.5, align="left", after=2.2, indent=0.16, hanging=0.16)

    def build(self):
        self.title_block()
        self.new_section(2)
        self.abstract()
        full_tables = {"TABLE I", "TABLE VII"}
        for kind, val in content.BLOCKS:
            if kind == "h1":
                self.h1(val)
            elif kind == "h2":
                self.h2(val)
            elif kind == "h3":
                self.h3(val)
            elif kind == "p":
                self.body(val)
            elif kind == "bull":
                for it in val:
                    self.bullet(it)
                self.para("", size=3, after=2)
            elif kind == "eq":
                self.equation(val[0])
            elif kind == "figure":
                full = bool(val.get("full"))
                if full and not self.in_full:
                    self.new_section(1)
                self.figure(val)
                if full and self.in_full:
                    self.new_section(2)
            elif kind == "table":
                full = val["caption"] in full_tables
                if full:
                    if not self.in_full:
                        self.new_section(1)
                    self.table(val, full=True)
                    if self.in_full:
                        self.new_section(2)
                else:
                    self.table(val, full=False)
            elif kind == "refs":
                self.refs(val)
        self.d.save(str(OUT))
        print("wrote", OUT.relative_to(ROOT), "eqs", self.eq_no)


if __name__ == "__main__":
    Doc().build()
