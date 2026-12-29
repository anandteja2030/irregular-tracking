"""Generate an IEEEtran LaTeX source for the NEURAL COMMAND paper."""
from __future__ import annotations

import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))
import content  # noqa: E402
import meta  # noqa: E402

OUT = ROOT / "NEURAL_COMMAND_IEEE_Research_Paper.tex"

SPECIAL = {
    "\\": r"\textbackslash{}", "&": r"\&", "%": r"\%", "$": r"\$", "#": r"\#",
    "_": r"\_", "{": r"\{", "}": r"\}", "~": r"\textasciitilde{}",
    "^": r"\textasciicircum{}", "<": r"\textless{}", ">": r"\textgreater{}",
}


def esc(s: str) -> str:
    return "".join(SPECIAL.get(ch, ch) for ch in str(s))


def plain_heading(text: str) -> str:
    m = re.match(r"^[IVX]+\.\s+(.*)$", text)
    return m.group(1) if m else text


def sub_heading(text: str) -> str:
    return re.sub(r"^[A-Z]\.\s+", "", text)


def sub3_heading(text: str) -> str:
    return re.sub(r"^\d+\)\s*", "", text)


def main():
    lines = []
    a = lines.append
    a(r"\documentclass[conference]{IEEEtran}")
    a(r"\usepackage{graphicx}")
    a(r"\usepackage{amsmath,amssymb}")
    a(r"\usepackage{array}")
    a(r"\usepackage{booktabs}")
    a(r"\usepackage{url}")
    a(r"\graphicspath{{NEURAL_COMMAND_IEEE_Figures/}}")
    a(r"\title{%s}" % esc(meta.TITLE))
    a(r"\author{")
    for i, au in enumerate(meta.AUTHORS):
        if i:
            a(r"\and")
        a(r"\IEEEauthorblockN{%s}" % esc(au["name"]))
        block = []
        if au.get("role"):
            block.append(r"\textit{%s, %s}" % (esc(au["role"]), esc(au["dept"])))
        else:
            block.append(r"\textit{%s}" % esc(au["dept"]))
        block.append(r"\textit{%s}" % esc(au["org"]))
        block.append(r"\textit{%s}" % esc(au["place"]))
        if au.get("extra"):
            block.append(esc(au["extra"]))
        block.append(r"\texttt{%s}" % esc(au["email"]))
        a(r"\IEEEauthorblockA{" + r"\\".join(block) + "}")
    a(r"}")
    a(r"\begin{document}")
    a(r"\maketitle")
    a(r"\begin{abstract}")
    a(esc(meta.ABSTRACT))
    a(r"\end{abstract}")
    a(r"\begin{IEEEkeywords}")
    a(esc(meta.KEYWORDS))
    a(r"\end{IEEEkeywords}")

    full_tables = {"TABLE I", "TABLE VII"}
    tab_no = 0
    fig_no = 0
    eq_no = 0
    for kind, val in content.BLOCKS:
        if kind == "h1":
            if val.strip().upper() == "REFERENCES":
                continue
            a(r"\section{%s}" % esc(plain_heading(val).title()))
        elif kind == "h2":
            a(r"\subsection{%s}" % esc(sub_heading(val)))
        elif kind == "h3":
            a(r"\subsubsection{%s}" % esc(sub3_heading(val)))
        elif kind == "p":
            a("")
            a(esc(val))
        elif kind == "bull":
            a(r"\begin{itemize}")
            for it in val:
                a(r"\item " + esc(it))
            a(r"\end{itemize}")
        elif kind == "eq":
            eq_no += 1
            a(r"\begin{equation}")
            a(val[1])
            a(r"\label{eq:%d}" % eq_no)
            a(r"\end{equation}")
        elif kind == "figure":
            fig_no += 1
            cap = re.sub(r"^Fig\.\s*\d+\.\s*", "", val["caption"])
            fname = val["file"]
            vector = re.sub(r"\.png$", ".pdf", fname)
            if (ROOT / "NEURAL_COMMAND_IEEE_Figures" / vector).exists():
                fname = vector
            full = bool(val.get("full"))
            env = "figure*" if full else "figure"
            width = r"\textwidth" if full else r"\columnwidth"
            a(r"\begin{%s}[!t]" % env)
            a(r"\centering")
            a(r"\includegraphics[width=%s]{%s}" % (width, fname))
            a(r"\caption{%s}" % esc(cap))
            a(r"\label{fig:%d}" % fig_no)
            a(r"\end{%s}" % env)
        elif kind == "table":
            tab_no += 1
            full = val["caption"] in full_tables
            ncol = len(val["headers"])
            width_macro = r"\textwidth" if full else r"\columnwidth"
            align = val.get("align", "l" * ncol)
            amap = {"l": r"\raggedright", "c": r"\centering", "r": r"\raggedleft"}
            fs = val.get("fs", 7.0)
            a(r"\begin{table*}[!t]" if full else r"\begin{table}[!t]")
            a(r"\centering")
            a(r"\caption{%s}" % esc(val["title"]))
            a(r"\label{tab:%d}" % tab_no)
            a(r"\fontsize{%.1f}{%.1f}\selectfont" % (fs, fs + 1.7))
            colspec = "".join(r">{%s\arraybackslash}p{%.3f%s}" % (amap[align[j]], f * 0.96, width_macro)
                              for j, f in enumerate(val["widths"]))
            a(r"\begin{tabular}{%s}" % colspec)
            a(r"\toprule")
            a(" & ".join(r"\textbf{%s}" % esc(h) for h in val["headers"]) + r" \\")
            a(r"\midrule")
            groups = dict(val.get("groups") or [])
            for i, row in enumerate(val["rows"]):
                if i in groups:
                    a(r"\addlinespace[1.5pt]")
                    a(r"\multicolumn{%d}{@{}l}{\textbf{%s}} \\" % (ncol, esc(groups[i])))
                    a(r"\addlinespace[0.5pt]")
                a(" & ".join(esc(c) for c in row) + r" \\")
            a(r"\bottomrule")
            a(r"\end{tabular}")
            if val.get("note"):
                a(r"\par\vspace{2pt}{\fontsize{6.2}{7.4}\selectfont\itshape %s}" % esc(val["note"]))
            a(r"\end{table*}" if full else r"\end{table}")
        elif kind == "refs":
            a("")
            a(r"\begin{thebibliography}{%d}" % len(val))
            for item in val:
                body = re.sub(r"^\[\d+\]\s*", "", item)
                a(r"\bibitem{r%s}" % re.match(r"\[(\d+)\]", item).group(1))
                a(esc(body))
            a(r"\end{thebibliography}")
    a(r"\end{document}")
    OUT.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("wrote", OUT.relative_to(ROOT), "lines", len(lines), "figs", fig_no, "tables", tab_no, "eqs", eq_no)


if __name__ == "__main__":
    main()
