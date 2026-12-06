#!/usr/bin/env python3
"""Build the anonymous two-column manuscript and appendix with Pandoc and Tectonic."""

from pathlib import Path
import re
import shutil
import subprocess
from tempfile import TemporaryDirectory


ROOT = Path(__file__).resolve().parent
MARKDOWN = "markdown+tex_math_single_backslash"
FIGURES = {
    "method_overview.pdf",
    "accuracy_cost.pdf",
    "paired_online_effects.pdf",
    "error_paths.pdf",
}
FIGURE_CAPTION = re.compile(r"^\*\*Figure ([\w.]+)\. (.+?)\*\*(.*)$", re.M)
VECTOR_LINK = re.compile(r"\[Vector PDF\]\((figures/[\w.-]+\.pdf)\)")
TABLE = re.compile(r"(?:(^\*\*Table [\w.]+\. .+?\*\*.*)\n\n)?((?:^\|.*\|\n)+)", re.M)
LOCAL_LINK = re.compile(r"(?:[ \t]*·[ \t]*|[ \t]+)?\[[^\]]+\]\((?!https?://)[^)\n]+\)")


def run(*args, data=None):
    result = subprocess.run(
        args, input=data, cwd=ROOT, text=True, encoding="utf-8", capture_output=True,
    )
    if result.returncode or re.search(r"citation \S+ not found", result.stderr, flags=re.I):
        raise RuntimeError(f"{args[0]} exited {result.returncode}\n{result.stdout}\n{result.stderr}")
    if result.stderr.strip():
        print(result.stderr.strip())
    return result.stdout


def latex(text):
    return run("pandoc", "--from", MARKDOWN, "--to=latex", data=text).strip()


def raw_latex(text):
    return "\n\n```{=latex}\n" + text + "\n```\n\n"


def floats(source):
    figures = set()

    def figure(match):
        number, lead, rest = match.groups()
        vector = VECTOR_LINK.search(rest)
        if not vector:
            return match.group()
        path = vector.group(1)
        filename = Path(path).name
        if not (ROOT / path).is_file() or filename in figures:
            raise ValueError(f"Missing or duplicate vector figure: {path}")
        figures.add(filename)
        description = VECTOR_LINK.split(rest.strip())[0].strip()
        caption = latex(f"**Figure {number}.** {lead} {description}".strip())
        return raw_latex(
            r"\begin{figure*}[t]" "\n"
            r"\centering" "\n"
            rf"\includegraphics[width=\textwidth]{{{path}}}" "\n"
            rf"\caption*{{{caption}}}" "\n"
            r"\end{figure*}"
        )

    def table(match):
        caption, table_source = match.groups()
        body = latex(table_source)
        if not body.startswith(r"\begin{longtable}[]") or not body.endswith(r"\end{longtable}"):
            raise ValueError("Pandoc emitted an unsupported table representation")
        alignments = [part.strip() for part in table_source.splitlines()[1].strip().strip("|").split("|")]
        columns = "".join("r" if cell.endswith(":") else "l" for cell in alignments)
        body = re.sub(r"\\begin{longtable}\[\]\{@\{\}.*?@\{\}\}",
                      lambda _: r"\begin{tabular*}{\linewidth}{@{\extracolsep{\fill}}" + columns + r"@{}}",
                      body, count=1, flags=re.S)
        body = re.sub(r"\\begin{minipage}\[b\]\{\\linewidth\}\\ragged(?:left|right|center)\s*",
                      "", body)
        body = re.sub(r"\s*\\end{minipage}", "", body)
        body = re.sub(r"^\\(?:endhead|endfirsthead|endfoot|endlastfoot|bottomrule).*?\n", "", body, flags=re.M)
        body = body.removesuffix(r"\end{longtable}") + "\\bottomrule\n\\end{tabular*}"
        label = rf"\caption*{{{latex(caption)}}}" if caption else ""
        return raw_latex(
            r"\begin{table*}[t]" "\n"
            r"\centering\small" "\n"
            f"{label}\n{body}\n"
            r"\end{table*}"
        )

    source = re.sub(r"^!\[[^\]]*\]\(figures/[^\n)]+(?:\s+[^)]*)?\)\s*$", "", source, flags=re.M)
    return TABLE.sub(table, FIGURE_CAPTION.sub(figure, source)), figures


def sections(source):
    source = re.sub(r"^## Appendix [A-Z]\.\s+", "## ", source, flags=re.M)
    return re.sub(r"^(#{2,5}) +(?:\d+(?:\.\d+)*\.? +)?", lambda m: m[1][1:] + " ", source, flags=re.M)


def manuscript():
    source = (ROOT / "MANUSCRIPT.md").read_text(encoding="utf-8")
    title_line, _, body = source.partition("\n")
    if not title_line.startswith("# "):
        raise ValueError("Expected a level-one title in MANUSCRIPT.md")
    abstract = re.match(r"\s*## Abstract\s*\n+(.*?)\n(?=## )", body, flags=re.S)
    if not abstract:
        raise ValueError("Expected an abstract before the numbered sections")
    main, used_figures = floats(body[abstract.end():])
    appendix, appendix_figures = floats((ROOT / "APPENDIX.md").read_text(encoding="utf-8"))
    if used_figures & appendix_figures or used_figures | appendix_figures != FIGURES:
        raise ValueError(f"Unexpected figure set: {used_figures | appendix_figures}")
    # Repository-relative evidence links remain in the Markdown review materials.
    main = LOCAL_LINK.sub("", sections(main)).strip()
    appendix = LOCAL_LINK.sub("", sections(appendix)).strip()
    front = (
        r"\twocolumn[{\centering"
        "\n" r"{\LARGE\bfseries " + latex(title_line[2:].strip()) + r"\par}"
        "\n" r"\vspace{0.6em}Anonymous submission\par\vspace{1em}"
        "\n" r"\begin{minipage}{0.92\textwidth}\small"
        "\n" r"\textbf{Abstract}\quad " + latex(abstract[1]) + "\n"
        r"\end{minipage}\par\vspace{1.1em}}]"
    )
    text = (
        raw_latex(front)
        + main + "\n\n"
        + raw_latex(r"\clearpage\balance")
        + "# References {.unnumbered}\n\n::: {#refs}\n:::\n"
        + raw_latex(r"\clearpage\nobalance\appendix\section*{Appendix}")
        + appendix + "\n"
    )
    return title_line[2:].strip(), text


def build():
    title, content = manuscript()
    with TemporaryDirectory(prefix="finance-submission-") as temporary:
        temp = Path(temporary)
        header = temp / "header.tex"
        header.write_text(
            r"\usepackage{booktabs,array,calc,graphicx,caption,microtype,etoolbox,balance}" "\n"
            r"\captionsetup{font=small,skip=5pt}" "\n"
            r"\AtBeginEnvironment{CSLReferences}{\footnotesize\raggedright}" "\n"
            r"\setlength{\columnsep}{0.26in}" "\n"
            r"\setlength{\dbltextfloatsep}{12pt plus 2pt minus 3pt}" "\n"
            r"\renewcommand{\topfraction}{0.9}" "\n"
            r"\renewcommand{\dbltopfraction}{0.90}" "\n"
            r"\renewcommand{\textfraction}{0.07}" "\n"
            r"\setcounter{dbltopnumber}{2}" "\n"
            r"\date{}" "\n", encoding="utf-8",
        )
        body = run(
            "pandoc", "--from", MARKDOWN, "--to=latex", "--standalone", "--citeproc",
            "--bibliography=references.bib", "--number-sections", "--wrap=none",
            "--metadata", f"title={title}", "--metadata", "author=Anonymous submission",
            "--variable", "documentclass=article", "--variable", "fontsize=11pt",
            "--variable", "papersize=letter", "--variable", "geometry=margin=0.87in",
            "--include-in-header", str(header), data=content,
        )
        # Pandoc uses the title metadata for PDF metadata and emits its own title block.
        # This build places the title and abstract together in the two-column top block.
        title_block = re.compile(r"(?m)^\\maketitle\n")
        body, count = title_block.subn("", body, count=1)
        if count != 1:
            raise ValueError("The Pandoc template no longer exposes the title block")
        body = re.sub(
            r"\\begin\{CSLReferences\}.*?\\end\{CSLReferences\}",
            lambda match: re.sub(r"\\url\{([^{}]+)\}", r"\\href{\1}{Paper}", match[0]),
            body, flags=re.S,
        )
        tex = temp / "submission.tex"
        tex.write_text(body, encoding="utf-8")
        (temp / "figures").mkdir()
        for name in FIGURES:
            shutil.copyfile(ROOT / "figures" / name, temp / "figures" / name)
        result = subprocess.run(
            ["tectonic", "submission.tex", "--keep-logs", "--untrusted",
             "--outdir", str(temp)],
            cwd=temp, text=True, encoding="utf-8", capture_output=True,
        )
        if result.returncode:
            raise RuntimeError(result.stdout + result.stderr)
        log = (temp / "submission.log").read_text(encoding="utf-8", errors="replace")
        for issue in re.findall(r"^.*(?:Overfull|Missing character|LaTeX Warning).*$", log, re.M):
            print(issue)
        output = ROOT / "submission.pdf"
        shutil.copyfile(temp / "submission.pdf", output)
        print(output)


if __name__ == "__main__":
    build()
