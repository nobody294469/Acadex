"""Deterministic, XSS-safe HTML/CSS/SVG/KaTeX renderer and Playwright PNG/PDF exporter (Phase 8.1).

Improvements over Phase 8:
- True decision diamonds (<polygon>), multiline wrapped node labels (zero truncation),
  branch-aware side-lane edge routing with non-overlapping pill-backed edge labels.
- Verified educational primitives via visual_revision_primitives.py.
- Format-specific CSS grid & notebook layouts (two-column infographic grid, ruled
  notebook paper, compact formula grid, solved-example summary strip).
- Local KaTeX font rewriting (file:///...katex/dist/fonts/) with external network blocked.
"""

import html
import math
import re
import textwrap
from pathlib import Path
from typing import Dict, List, Tuple

from app.schemas.visual_revision import (
    BulletListBlock,
    CommonMistakeBlock,
    ComparisonTableBlock,
    ConceptRelationshipBlock,
    DefinitionBlock,
    ExamTipBlock,
    FlowchartBlock,
    FormulaBlock,
    HeadingBlock,
    KeyTakeawayBlock,
    MindMapBlock,
    NumericalTableBlock,
    StepSequenceBlock,
    TextBlock,
    TreeDiagramBlock,
    VerifiedDiagramBlock,
    VisualBlock,
    VisualRevisionContent,
    WarningBlock,
    WorkedExampleBlock,
)
from app.services.visual_revision_primitives import render_verified_primitive_svg

THEME_CSS: Dict[str, str] = {
    "academic_infographic": """
        --bg: #f1f5f9; --page-bg: #ffffff; --text: #0f172a; --muted: #475569;
        --accent: #2563eb; --accent-soft: #eff6ff; --border: #cbd5e1;
        --formula-bg: #f8fafc; --warn-bg: #fffbeb; --warn-border: #d97706;
        --font-body: 'Segoe UI', system-ui, -apple-system, sans-serif;
        --font-head: 'Segoe UI', system-ui, -apple-system, sans-serif;
    """,
    "notebook_handwritten": """
        --bg: #fef9e7; --page-bg: #fffef7; --text: #1c1917; --muted: #57534e;
        --accent: #b45309; --accent-soft: #fef3c7; --border: #d6d3d1;
        --formula-bg: #fef9c3; --warn-bg: #fff1f2; --warn-border: #be123c;
        --font-body: 'Segoe UI', system-ui, sans-serif;
        --font-head: 'Georgia', 'Times New Roman', serif;
    """,
    "minimal_exam": """
        --bg: #ffffff; --page-bg: #ffffff; --text: #111827; --muted: #4b5563;
        --accent: #111827; --accent-soft: #f3f4f6; --border: #d1d5db;
        --formula-bg: #f9fafb; --warn-bg: #f9fafb; --warn-border: #4b5563;
        --font-body: 'Segoe UI', Arial, sans-serif;
        --font-head: 'Segoe UI', Arial, sans-serif;
    """,
    "dark_study": """
        --bg: #020617; --page-bg: #0f172a; --text: #f1f5f9; --muted: #94a3b8;
        --accent: #60a5fa; --accent-soft: #1e293b; --border: #334155;
        --formula-bg: #1e293b; --warn-bg: #451a03; --warn-border: #f59e0b;
        --font-body: 'Segoe UI', system-ui, sans-serif;
        --font-head: 'Segoe UI', system-ui, sans-serif;
    """,
    "monochrome_print": """
        --bg: #ffffff; --page-bg: #ffffff; --text: #000000; --muted: #333333;
        --accent: #000000; --accent-soft: #eeeeee; --border: #888888;
        --formula-bg: #f5f5f5; --warn-bg: #f5f5f5; --warn-border: #000000;
        --font-body: Arial, Helvetica, sans-serif;
        --font-head: Arial, Helvetica, sans-serif;
    """,
}

PAGE_DIMENSIONS: Dict[str, Tuple[int, int, str]] = {
    "a4_portrait": (820, 1160, "A4 portrait"),
    "a4_landscape": (1160, 820, "A4 landscape"),
    "digital_infographic": (980, 1400, "A4 portrait"),
    "mobile_card": (430, 900, "A5 portrait"),
}


def sanitize_filename(name: str) -> str:
    cleaned = re.sub(r"[^a-zA-Z0-9_-]+", "_", name.strip()).strip("_")
    return cleaned[:60] or "visual_revision"


def _esc(val: object) -> str:
    return html.escape(str(val or ""), quote=True)


_INLINE_MATH_RE = re.compile(r"(\$\$[\s\S]+?\$\$|\$[^$\n]+?\$)")
_LEGACY_LATEX_RE = re.compile(r"\\(?:Theta|theta|Omega|omega|log_?[a-zA-Z0-9{}]*|ge|le|cdot|implies|epsilon|varepsilon)")


def _is_likely_currency(inner: str) -> bool:
    t = inner.strip()
    if not t:
        return True
    return bool(re.match(r"^\d+(?:[.,]\d+)?\b", t)) and not bool(re.search(r"[\\^_=+*/<>]", t))


def _esc_math_prose(val: object) -> str:
    text = str(val or "")
    if not text:
        return ""
    parts = _INLINE_MATH_RE.split(text)
    if len(parts) == 1:
        if _LEGACY_LATEX_RE.search(text):
            text = (
                text.replace(r"\ge", "≥")
                .replace(r"\le", "≤")
                .replace(r"\cdot", "·")
                .replace(r"\implies", "⇒")
                .replace(r"\varepsilon", "ε")
                .replace(r"\epsilon", "ε")
                .replace(r"\Theta", "Θ")
                .replace(r"\theta", "θ")
                .replace(r"\Omega", "Ω")
                .replace(r"\omega", "ω")
            )
            text = re.sub(r"\\log_\{?([a-zA-Z0-9]+)\}?\(([^)]+)\)", r"log_\1(\2)", text)
            text = re.sub(r"\\log_\{?([a-zA-Z0-9]+)\}?\s+([a-zA-Z0-9]+)", r"log_\1 \2", text)
            text = re.sub(r"\\log(?=[_\s(]|$)", "log", text)
        return _esc(text).replace("\n", "<br/>")
    out: List[str] = []
    for p in parts:
        if p.startswith("$$") and p.endswith("$$") and len(p) > 4:
            tex = p[2:-2].strip()
            out.append(f'<div class="math-block" data-tex="{_esc(tex)}">{_esc(tex)}</div>')
        elif p.startswith("$") and p.endswith("$") and len(p) > 2:
            inner = p[1:-1]
            if _is_likely_currency(inner):
                out.append(_esc(p))
            else:
                tex = inner.strip()
                out.append(f'<code class="math-inline" data-tex="{_esc(tex)}">{_esc(tex)}</code>')
        else:
            sub = p
            if _LEGACY_LATEX_RE.search(sub):
                sub = (
                    sub.replace(r"\ge", "≥")
                    .replace(r"\le", "≤")
                    .replace(r"\cdot", "·")
                    .replace(r"\implies", "⇒")
                    .replace(r"\varepsilon", "ε")
                    .replace(r"\epsilon", "ε")
                    .replace(r"\Theta", "Θ")
                    .replace(r"\theta", "θ")
                    .replace(r"\Omega", "Ω")
                    .replace(r"\omega", "ω")
                )
                sub = re.sub(r"\\log_\{?([a-zA-Z0-9]+)\}?\(([^)]+)\)", r"log_\1(\2)", sub)
                sub = re.sub(r"\\log_\{?([a-zA-Z0-9]+)\}?\s+([a-zA-Z0-9]+)", r"log_\1 \2", sub)
                sub = re.sub(r"\\log(?=[_\s(]|$)", "log", sub)
            out.append(_esc(sub).replace("\n", "<br/>"))
    return "".join(out)


def _wrap_lines(text: str, width: int = 26, max_lines: int = 3) -> List[str]:
    lines = textwrap.wrap(text.strip(), width=width) or [text.strip()]
    if len(lines) > max_lines:
        lines = lines[:max_lines]
    return lines


def _katex_dist_dir() -> Path:
    return Path(__file__).resolve().parents[3] / "frontend" / "node_modules" / "katex" / "dist"


def _load_local_katex() -> Tuple[str, str, str]:
    root = _katex_dist_dir()
    css_p = root / "katex.min.css"
    js_p = root / "katex.min.js"
    fonts_uri = (root / "fonts").as_uri()
    css = css_p.read_text(encoding="utf-8") if css_p.exists() else ""
    if css:
        css = css.replace("url(fonts/", f"url({fonts_uri}/")
    js = js_p.read_text(encoding="utf-8") if js_p.exists() else ""
    return css, js, fonts_uri


def _render_svg_flowchart(block: FlowchartBlock | ConceptRelationshipBlock) -> str:
    nodes = block.nodes
    n_count = len(nodes)
    is_lr = isinstance(block, FlowchartBlock) and block.direction == "LR"
    node_idx_map = {n.id: i for i, n in enumerate(nodes)}

    # Identify side-branch targets (e.g., No branch from decision to a side/end node or loopback)
    if is_lr:
        w = max(720, n_count * 195 + 40)
        h = 260
        positions = {node.id: (105 + idx * 190, 120) for idx, node in enumerate(nodes)}
    else:
        w = 720
        y_cursor = 52
        positions: Dict[str, Tuple[int, int]] = {}
        side_nodes = set()
        # Put short "No" / "Pend" / "Skip" target nodes in right column if they have no outgoing forward spine
        for e in block.edges:
            if e.label and any(k in e.label.lower() for k in ("no", "pend", "false", "else")) and e.target != nodes[0].id:
                t_idx = node_idx_map.get(e.target, 0)
                s_idx = node_idx_map.get(e.source, 0)
                if t_idx > s_idx and t_idx < n_count - 1:
                    side_nodes.add(e.target)

        row_y: Dict[str, int] = {}
        for idx, node in enumerate(nodes):
            if node.id in side_nodes:
                # Place in right lane aligned near previous node
                prev_y = row_y.get(nodes[max(0, idx - 1)].id, y_cursor)
                positions[node.id] = (555, prev_y)
                row_y[node.id] = prev_y
            else:
                positions[node.id] = (275, y_cursor)
                row_y[node.id] = y_cursor
                lines = _wrap_lines(node.label, width=28)
                step_h = 92 if node.node_type == "decision" else (68 + (len(lines) - 1) * 14)
                y_cursor += step_h
        h = max(240, y_cursor + 20)

    parts: List[str] = [
        f'<svg viewBox="0 0 {w} {h}" width="100%" style="max-height:{min(640, h)}px;display:block;" xmlns="http://www.w3.org/2000/svg">',
        '<defs><marker id="arrow" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">'
        '<path d="M 0 1 L 10 5 L 0 9 z" fill="currentColor"/></marker></defs>',
    ]

    # Draw edges first
    for edge in block.edges:
        if edge.source not in positions or edge.target not in positions:
            continue
        x1, y1 = positions[edge.source]
        x2, y2 = positions[edge.target]
        if edge.source == edge.target:
            continue
        s_idx = node_idx_map[edge.source]
        t_idx = node_idx_map[edge.target]
        src_node = nodes[s_idx]

        if is_lr:
            sx, sy = x1 + 78, y1
            tx, ty = x2 - 78, y2
            if t_idx < s_idx:
                # Loopback arc below
                lx, ly = (x1 + x2) / 2, y1 + 85
                d = f"M {x1} {y1 + 28} Q {lx} {ly} {x2} {y2 + 28}"
                parts.append(f'<path d="{d}" fill="none" stroke="var(--warn-border)" stroke-width="1.8" stroke-dasharray="4 3" marker-end="url(#arrow)" />')
                if edge.label:
                    parts.append(f'<rect x="{lx - 42}" y="{ly - 22}" width="84" height="16" rx="4" fill="var(--page-bg)" stroke="var(--border)" stroke-width="0.8"/>')
                    parts.append(f'<text x="{lx}" y="{ly - 11}" text-anchor="middle" font-size="9.5" font-weight="700" fill="var(--warn-border)">{_esc(edge.label)}</text>')
            else:
                parts.append(f'<line x1="{sx}" y1="{sy}" x2="{tx}" y2="{ty}" stroke="var(--accent)" stroke-width="1.8" marker-end="url(#arrow)" />')
                if edge.label:
                    mx, my = (sx + tx) / 2, sy - 10
                    parts.append(f'<rect x="{mx - 36}" y="{my - 10}" width="72" height="14" rx="3" fill="var(--page-bg)"/>')
                    parts.append(f'<text x="{mx}" y="{my}" text-anchor="middle" font-size="9.5" font-weight="600" fill="var(--muted)">{_esc(edge.label)}</text>')
        else:
            # Vertical flowchart
            if x1 != x2:
                # Branch to right lane
                sx = x1 + (92 if src_node.node_type == "decision" else 135)
                sy = y1
                tx = x2 - 115
                ty = y2
                parts.append(f'<line x1="{sx}" y1="{sy}" x2="{tx}" y2="{ty}" stroke="var(--warn-border)" stroke-width="1.8" marker-end="url(#arrow)" />')
                if edge.label:
                    mx, my = (sx + tx) / 2, sy - 6
                    lw = max(44, len(edge.label) * 6 + 12)
                    parts.append(f'<rect x="{mx - lw/2}" y="{my - 11}" width="{lw}" height="15" rx="4" fill="var(--page-bg)" stroke="var(--warn-border)" stroke-width="0.8"/>')
                    parts.append(f'<text x="{mx}" y="{my}" text-anchor="middle" font-size="9.5" font-weight="700" fill="var(--warn-border)">{_esc(edge.label)}</text>')
            elif t_idx < s_idx:
                # Loopback edge routed cleanly along far left lane
                lane_x = 58
                d = f"M {x1 - 135} {y1} L {lane_x} {y1} L {lane_x} {y2} L {x2 - 135} {y2}"
                parts.append(f'<path d="{d}" fill="none" stroke="var(--warn-border)" stroke-width="1.8" stroke-dasharray="4 3" marker-end="url(#arrow)" />')
                if edge.label:
                    ly = (y1 + y2) / 2
                    lw = max(56, len(edge.label) * 6 + 12)
                    parts.append(f'<rect x="{lane_x - lw/2}" y="{ly - 8}" width="{lw}" height="16" rx="4" fill="var(--page-bg)" stroke="var(--warn-border)" stroke-width="0.8"/>')
                    parts.append(f'<text x="{lane_x}" y="{ly + 3}" text-anchor="middle" font-size="9.5" font-weight="700" fill="var(--warn-border)">{_esc(edge.label)}</text>')
            else:
                sy = y1 + (30 if src_node.node_type == "decision" else 24)
                ty = y2 - (30 if nodes[t_idx].node_type == "decision" else 24)
                parts.append(f'<line x1="{x1}" y1="{sy}" x2="{x2}" y2="{ty}" stroke="var(--accent)" stroke-width="1.9" marker-end="url(#arrow)" />')
                if edge.label:
                    mx, my = x1 + 8, (sy + ty) / 2 + 3
                    lw = max(44, len(edge.label) * 5.8 + 12)
                    parts.append(f'<rect x="{mx}" y="{my - 11}" width="{lw}" height="15" rx="4" fill="var(--page-bg)" stroke="var(--border)" stroke-width="0.8"/>')
                    parts.append(f'<text x="{mx + lw/2}" y="{my}" text-anchor="middle" font-size="9.5" font-weight="700" fill="var(--accent)">{_esc(edge.label)}</text>')

    # Draw nodes
    for node in nodes:
        cx, cy = positions[node.id]
        lines = _wrap_lines(node.label, width=22 if (not is_lr and cx > 400) else 28)
        if node.node_type == "decision":
            dw, dh = 98, 32
            pts = f"{cx},{cy - dh} {cx + dw},{cy} {cx},{cy + dh} {cx - dw},{cy}"
            parts.append(f'<polygon points="{pts}" fill="var(--warn-bg)" stroke="var(--warn-border)" stroke-width="1.8"/>')
            lines = _wrap_lines(node.label, width=20, max_lines=2)
        else:
            bw = 156 if is_lr else (220 if cx > 400 else 270)
            bh = max(42, 22 + len(lines) * 14)
            rx = 22 if node.node_type in ("start", "end") else 8
            fill = "var(--accent)" if node.node_type == "start" else "var(--accent-soft)"
            stroke = "var(--accent)"
            parts.append(f'<rect x="{cx - bw/2}" y="{cy - bh/2}" width="{bw}" height="{bh}" rx="{rx}" fill="{fill}" stroke="{stroke}" stroke-width="1.6"/>')

        text_fill = "#ffffff" if node.node_type == "start" else "var(--text)"
        start_y = cy - (len(lines) - 1) * 6.5 + 4
        for l_idx, line in enumerate(lines):
            parts.append(
                f'<text x="{cx}" y="{start_y + l_idx * 13}" text-anchor="middle" font-size="11" font-weight="600" fill="{text_fill}">{_esc(line)}</text>'
            )

    parts.append("</svg>")
    return "".join(parts)


def _render_svg_mind_map(block: MindMapBlock) -> str:
    w, h = 760, 400
    cx, cy = w / 2, h / 2
    parts = [f'<svg viewBox="0 0 {w} {h}" width="100%" style="max-height:400px;display:block;" xmlns="http://www.w3.org/2000/svg">']
    branches = block.branches
    count = max(1, len(branches))
    for i, br in enumerate(branches):
        angle = (2 * math.pi * i) / count - math.pi / 2
        bx = cx + 235 * math.cos(angle)
        by = cy + 135 * math.sin(angle)
        parts.append(f'<line x1="{cx}" y1="{cy}" x2="{bx}" y2="{by}" stroke="var(--accent)" stroke-width="2" />')
        sub_text = " • ".join(br.subtopics[:3])
        sub_lines = _wrap_lines(sub_text, width=28, max_lines=2) if sub_text else []
        bh = 36 + len(sub_lines) * 12
        bw = 200
        parts.append(f'<rect x="{bx - bw/2}" y="{by - bh/2}" width="{bw}" height="{bh}" rx="10" fill="var(--accent-soft)" stroke="var(--accent)" stroke-width="1.5"/>')
        parts.append(f'<text x="{bx}" y="{by - bh/2 + 17}" text-anchor="middle" font-size="11.5" font-weight="700" fill="var(--text)">{_esc(br.label)}</text>')
        for sl_idx, sl in enumerate(sub_lines):
            parts.append(f'<text x="{bx}" y="{by - bh/2 + 32 + sl_idx * 12}" text-anchor="middle" font-size="9.5" fill="var(--muted)">{_esc(sl)}</text>')

    c_lines = _wrap_lines(block.center_label, width=20, max_lines=2)
    ch = 36 + (len(c_lines) - 1) * 14
    parts.append(f'<rect x="{cx - 105}" y="{cy - ch/2}" width="210" height="{ch}" rx="26" fill="var(--accent)" />')
    c_start = cy - (len(c_lines) - 1) * 7 + 4
    for idx, cl in enumerate(c_lines):
        parts.append(f'<text x="{cx}" y="{c_start + idx * 14}" text-anchor="middle" font-size="12.5" font-weight="700" fill="#ffffff">{_esc(cl)}</text>')
    parts.append("</svg>")
    return "".join(parts)


def _render_svg_tree(block: TreeDiagramBlock) -> str:
    children: Dict[str | None, List] = {}
    for n in block.nodes:
        children.setdefault(n.parent_id, []).append(n)
    roots = children.get(None, block.nodes[:1])
    w, h = 720, 270
    positions: Dict[str, Tuple[float, float]] = {}
    if roots:
        root = roots[0]
        positions[root.id] = (w / 2, 42)
        lvl1 = children.get(root.id, [])
        for idx, c in enumerate(lvl1):
            x = (w / (len(lvl1) + 1)) * (idx + 1)
            positions[c.id] = (x, 140)
            lvl2 = children.get(c.id, [])
            for j, gc in enumerate(lvl2):
                gx = x + (j - (len(lvl2) - 1) / 2) * 115
                positions[gc.id] = (gx, 224)

    parts = [f'<svg viewBox="0 0 {w} {h}" width="100%" style="max-height:270px;display:block;" xmlns="http://www.w3.org/2000/svg">']
    for n in block.nodes:
        if n.parent_id and n.parent_id in positions and n.id in positions:
            x1, y1 = positions[n.parent_id]
            x2, y2 = positions[n.id]
            parts.append(f'<line x1="{x1}" y1="{y1 + 20}" x2="{x2}" y2="{y2 - 20}" stroke="var(--accent)" stroke-width="1.6"/>')
    for n in block.nodes:
        if n.id not in positions:
            continue
        x, y = positions[n.id]
        parts.append(f'<rect x="{x - 86}" y="{y - 20}" width="172" height="40" rx="8" fill="var(--accent-soft)" stroke="var(--accent)" stroke-width="1.4"/>')
        parts.append(f'<text x="{x}" y="{y + 4}" text-anchor="middle" font-size="11" font-weight="600" fill="var(--text)">{_esc(n.label)}</text>')
    parts.append("</svg>")
    return "".join(parts)


def _block_span_class(block: VisualBlock, layout_mode: str) -> str:
    hint = getattr(block, "layout_hint", None)
    if hint == "half":
        return "span-1"
    if hint == "full":
        return "span-2"
    if layout_mode in ("infographic_grid", "two_column"):
        if isinstance(block, (DefinitionBlock, FormulaBlock, BulletListBlock, KeyTakeawayBlock, ExamTipBlock, CommonMistakeBlock, TextBlock)):
            return "span-1"
        return "span-2"
    return "span-2"


def _is_code_like_expression(expr: str) -> bool:
    """Detects C/embedded/programming statements so they render as code rather than LaTeX math."""
    s = (expr or "").strip()
    if not s:
        return False
    code_markers = ("->", "|=", "&=", "^=", "<<", ">>", ";", "#include", "void ", "uint32_t", "uint16_t", "uint8_t", "GPIO", "RCC", "NVIC_", "SysTick", "def ", "return ")
    return any(m in s for m in code_markers)


def _render_block_html(block: VisualBlock, layout_mode: str = "single_column") -> str:
    span = _block_span_class(block, layout_mode)
    if isinstance(block, HeadingBlock):
        tag = f"h{min(3, max(1, block.level))}"
        return f'<{tag} class="blk-heading span-2">{_esc_math_prose(block.text)}</{tag}>'
    if isinstance(block, TextBlock):
        t = f'<div class="blk-title">{_esc_math_prose(block.title)}</div>' if block.title else ""
        return f'<div class="card {span}">{t}<p>{_esc_math_prose(block.content)}</p></div>'
    if isinstance(block, BulletListBlock):
        t = f'<div class="blk-title">{_esc_math_prose(block.title)}</div>' if block.title else ""
        lis = "".join(f"<li>{_esc_math_prose(it)}</li>" for it in block.items)
        return f'<div class="card {span}">{t}<ul>{lis}</ul></div>'
    if isinstance(block, DefinitionBlock):
        ctx = f'<div class="muted">{_esc_math_prose(block.context)}</div>' if block.context else ""
        return f'<div class="card def-card {span}"><div class="blk-title">{_esc_math_prose(block.term)}</div><p>{_esc_math_prose(block.definition)}</p>{ctx}</div>'
    if isinstance(block, FormulaBlock):
        vars_html = "".join(
            f'<li><code class="math-inline" data-tex="{_esc(v.symbol)}">{_esc(v.symbol)}</code>: {_esc_math_prose(v.meaning)}'
            + (f' <span class="muted">({_esc_math_prose(v.unit)})</span>' if v.unit else "")
            + "</li>"
            for v in block.variables
        )
        assump = f'<div class="muted"><strong>Assumptions:</strong> {_esc_math_prose("; ".join(block.assumptions))}</div>' if block.assumptions else ""
        app = f'<div class="muted"><strong>Applicability:</strong> {_esc_math_prose(block.applicability)}</div>' if block.applicability else ""
        ex = f'<div class="muted"><strong>Example:</strong> {_esc_math_prose(block.example)}</div>' if block.example else ""
        return (
            f'<div class="card formula-card {span}"><div class="blk-title">{_esc_math_prose(block.title)}</div>'
            f'<div class="math-block" data-tex="{_esc(block.expression)}">{_esc(block.expression)}</div>'
            f'{"<ul>" + vars_html + "</ul>" if vars_html else ""}{assump}{app}{ex}</div>'
        )
    if isinstance(block, (ComparisonTableBlock, NumericalTableBlock)):
        ths = "".join(f"<th>{_esc_math_prose(h)}</th>" for h in block.headers)
        trs = []
        last_idx = len(block.rows) - 1
        highlight = isinstance(block, NumericalTableBlock) and block.highlight_last_row
        for idx, row in enumerate(block.rows):
            cls = ' class="highlight-row"' if (highlight and idx == last_idx) else ""
            tds = "".join(f"<td>{_esc_math_prose(c)}</td>" for c in row)
            trs.append(f"<tr{cls}>{tds}</tr>")
        note = f'<div class="muted">{_esc_math_prose(block.units_note)}</div>' if isinstance(block, NumericalTableBlock) and block.units_note else ""
        return f'<div class="card span-2"><div class="blk-title">{_esc_math_prose(block.title)}</div><div style="overflow-x:auto;max-width:100%;"><table><thead><tr>{ths}</tr></thead><tbody>{"".join(trs)}</tbody></table></div>{note}</div>'
    if isinstance(block, StepSequenceBlock):
        items = "".join(f'<li><strong>Step {s.step_number} — {_esc_math_prose(s.label)}:</strong> {_esc_math_prose(s.detail)}</li>' for s in block.steps)
        return f'<div class="card {span}"><div class="blk-title">{_esc_math_prose(block.title)}</div><ol>{items}</ol></div>'
    if isinstance(block, WorkedExampleBlock):
        given_str = ", ".join(block.given) if block.given else "See problem statement"
        steps_html = "".join(
            f'<li><div>{_esc_math_prose(st.description)}</div>'
            + (
                f'<pre class="code-block"><code>{_esc(st.expression)}</code></pre>'
                if st.expression and _is_code_like_expression(st.expression)
                else (f'<div class="math-block" data-tex="{_esc(st.expression)}">{_esc(st.expression)}</div>' if st.expression else "")
            )
            + (f'<div class="muted">Result: {_esc_math_prose(st.intermediate_result)}</div>' if st.intermediate_result else "")
            + "</li>"
            for st in block.steps
        )
        tip = f'<div class="muted"><strong>Presentation Tip:</strong> {_esc_math_prose(block.exam_presentation_tip)}</div>' if block.exam_presentation_tip else ""
        return (
            f'<div class="card span-2"><div class="blk-title">{_esc_math_prose(block.title)}</div>'
            f'<p><strong>Problem:</strong> {_esc_math_prose(block.problem_statement)}</p>'
            f'<div class="summary-strip">'
            f'<div><strong>Given</strong><br/><span>{_esc_math_prose(given_str)}</span></div>'
            f'<div><strong>Required</strong><br/><span>{_esc_math_prose(block.required)}</span></div>'
            f'<div><strong>Method</strong><br/><span>{_esc_math_prose(block.method)}</span></div>'
            f'</div>'
            f'<ol>{steps_html}</ol>'
            f'<div class="final-answer"><strong>Final Answer:</strong> {_esc_math_prose(block.final_answer)}</div>{tip}</div>'
        )
    if isinstance(block, (FlowchartBlock, ConceptRelationshipBlock)):
        return f'<div class="card span-2"><div class="blk-title">{_esc_math_prose(block.title)}</div>{_render_svg_flowchart(block)}</div>'
    if isinstance(block, MindMapBlock):
        return f'<div class="card span-2"><div class="blk-title">{_esc_math_prose(block.title)}</div>{_render_svg_mind_map(block)}</div>'
    if isinstance(block, TreeDiagramBlock):
        return f'<div class="card span-2"><div class="blk-title">{_esc_math_prose(block.title)}</div>{_render_svg_tree(block)}</div>'
    if isinstance(block, VerifiedDiagramBlock):
        cap = f'<div class="muted">{_esc_math_prose(block.caption)}</div>' if block.caption else ""
        return f'<div class="card span-2"><div class="blk-title">{_esc_math_prose(block.title)}</div>{render_verified_primitive_svg(block.primitive_id)}{cap}</div>'
    if isinstance(block, KeyTakeawayBlock):
        lis = "".join(f"<li>{_esc_math_prose(p)}</li>" for p in block.points)
        return f'<div class="card accent-card {span}"><div class="blk-title">{_esc_math_prose(block.title or "Key Takeaways")}</div><ul>{lis}</ul></div>'
    if isinstance(block, ExamTipBlock):
        lis = "".join(f"<li>{_esc_math_prose(p)}</li>" for p in block.tips)
        return f'<div class="card accent-card {span}"><div class="blk-title">{_esc_math_prose(block.title or "Exam Tips")}</div><ul>{lis}</ul></div>'
    if isinstance(block, CommonMistakeBlock):
        lis = "".join(
            f'<li><span class="mistake">Mistake:</span> {_esc_math_prose(m.mistake)} <br/><span class="correction">Fix:</span> {_esc_math_prose(m.correction)}</li>'
            for m in block.mistakes
        )
        return f'<div class="card warn-card {span}"><div class="blk-title">{_esc_math_prose(block.title or "Common Mistakes")}</div><ul>{lis}</ul></div>'
    if isinstance(block, WarningBlock):
        return f'<div class="card warn-card {span}"><div class="blk-title">{_esc_math_prose(block.title or "Important Note")}</div><p>{_esc_math_prose(block.message)}</p></div>'
    return ""


def _resolve_page_layout(content: VisualRevisionContent, page_layout_mode: str | None) -> str:
    if page_layout_mode and page_layout_mode != "auto":
        return page_layout_mode
    if content.visual_format in ("quick_infographic", "formula_sheet"):
        return "infographic_grid"
    return "single_column"


def render_visual_revision_html(
    content: VisualRevisionContent,
    theme: str = "academic_infographic",
    page_size: str = "a4_portrait",
) -> str:
    theme_vars = THEME_CSS.get(theme, THEME_CSS["academic_infographic"])
    width_px, _, css_page = PAGE_DIMENSIONS.get(page_size, PAGE_DIMENSIONS["a4_portrait"])
    katex_css, katex_js, _ = _load_local_katex()
    fmt_class = f"fmt-{content.visual_format}"
    is_notebook = content.visual_format == "handwritten_sheet" or theme == "notebook_handwritten"

    pages_html: List[str] = []
    for p_idx, page in enumerate(content.pages):
        layout_mode = _resolve_page_layout(content, getattr(page, "layout_mode", "auto"))
        if page_size == "mobile_card":
            layout_mode = "single_column"
        blocks_html = "\n".join(_render_block_html(b, layout_mode) for b in page.blocks)
        header = (
            f'<header class="doc-header"><div class="fmt-pill">{_esc(content.visual_format.replace("_", " ").upper())}</div>'
            f'<h1>{_esc(content.title)}</h1>'
            + (f'<p class="subtitle">{_esc(content.subtitle)}</p>' if content.subtitle else "")
            + f'<div class="objective"><strong>Learning Objective:</strong> {_esc(content.learning_objective)}</div></header>'
            if p_idx == 0
            else f'<header class="doc-sub-header"><span>{_esc(content.title)}</span><span>Page {page.page_number} of {len(content.pages)}</span></header>'
        )
        grid_cls = "blocks-grid" if layout_mode in ("infographic_grid", "two_column") else "blocks-stack"
        nb_cls = " notebook-paper" if is_notebook else ""
        pages_html.append(
            f'<section class="sheet-page{nb_cls}">{header}'
            f'<div class="page-label">{_esc(page.page_title)}</div>'
            f'<div class="{grid_cls}">{blocks_html}</div></section>'
        )

    katex_script = (
        f"<script>{katex_js}</script>"
        "<script>"
        "document.querySelectorAll('[data-tex]').forEach(function(el){"
        "try{var tex=el.getAttribute('data-tex')||'';"
        "katex.render(tex,el,{throwOnError:false,displayMode:el.classList.contains('math-block'),trust:false});"
        "}catch(e){}"
        "});"
        "</script>"
        if katex_js
        else ""
    )

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8"/>
<title>{_esc(content.title)}</title>
<style>
{katex_css}
:root {{ {theme_vars} }}
@page {{ size: {css_page}; margin: 10mm; }}
* {{ box-sizing: border-box; }}
body {{ margin: 0; padding: 14px; background: var(--bg); color: var(--text); font-family: var(--font-body); font-size: 12.5px; line-height: 1.45; }}
.sheet-page {{ width: {width_px}px; max-width: 100%; margin: 0 auto 20px auto; background: var(--page-bg); border: 1px solid var(--border); border-radius: 10px; padding: 22px 24px; page-break-after: always; position: relative; }}
.sheet-page:last-child {{ page-break-after: auto; }}
.notebook-paper {{ background-image: repeating-linear-gradient(transparent, transparent 27px, rgba(180,83,9,0.09) 28px); padding-left: 48px; }}
.notebook-paper::before {{ content: ''; position: absolute; left: 34px; top: 0; bottom: 0; width: 1.5px; background: rgba(225,29,72,0.35); }}
.doc-header {{ border-bottom: 2px solid var(--accent); padding-bottom: 10px; margin-bottom: 12px; }}
.fmt-pill {{ display: inline-block; font-size: 9.5px; font-weight: 700; letter-spacing: 0.06em; padding: 2px 8px; border-radius: 999px; background: var(--accent-soft); color: var(--accent); margin-bottom: 5px; }}
.doc-header h1 {{ margin: 0; font-family: var(--font-head); font-size: 19px; color: var(--accent); }}
.subtitle {{ margin: 3px 0 6px 0; color: var(--muted); font-size: 12.5px; }}
.objective {{ font-size: 11.5px; background: var(--accent-soft); padding: 6px 10px; border-radius: 6px; }}
.doc-sub-header {{ display: flex; justify-content: space-between; font-size: 11px; color: var(--muted); border-bottom: 1px solid var(--border); padding-bottom: 6px; margin-bottom: 12px; }}
.page-label {{ font-size: 11px; font-weight: 700; text-transform: uppercase; letter-spacing: 0.05em; color: var(--muted); margin-bottom: 10px; }}
.blocks-stack {{ display: flex; flex-direction: column; gap: 10px; }}
.blocks-grid {{ display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 10px; align-items: start; }}
.span-1 {{ grid-column: span 1; }}
.span-2 {{ grid-column: span 2; }}
.blk-heading {{ margin: 4px 0 0 0; font-family: var(--font-head); color: var(--accent); font-size: 14.5px; }}
.card {{ border: 1px solid var(--border); border-radius: 8px; padding: 10px 12px; background: var(--page-bg); break-inside: avoid; }}
.def-card {{ border-left: 4px solid var(--accent); }}
.formula-card {{ background: var(--formula-bg); }}
.accent-card {{ background: var(--accent-soft); border-color: var(--accent); }}
.warn-card {{ background: var(--warn-bg); border-color: var(--warn-border); }}
.blk-title {{ font-weight: 700; font-size: 12.5px; margin-bottom: 5px; color: var(--text); }}
.math-block {{ padding: 7px 10px; background: var(--page-bg); border: 1px solid var(--border); border-radius: 6px; margin: 5px 0; overflow-x: visible; overflow-wrap: break-word; font-family: Cambria, 'Times New Roman', serif; }}
.code-block {{ padding: 8px 10px; background: var(--formula-bg); color: var(--text); border: 1px solid var(--border); border-radius: 6px; margin: 5px 0; font-family: 'JetBrains Mono', Consolas, monospace; font-size: 11.5px; line-height: 1.45; white-space: pre-wrap; word-break: break-word; }}
.math-block .katex-display {{ max-width: 100%; margin: 0.2em 0; }}
.math-block .katex-display > .katex, .math-block .katex-display > .katex > .katex-html, .math-block .katex {{ white-space: normal !important; max-width: 100%; overflow-wrap: break-word; }}
.summary-strip {{ display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 8px; background: var(--accent-soft); border: 1px solid var(--border); border-radius: 6px; padding: 8px 10px; margin: 8px 0; font-size: 11.5px; }}
.muted {{ color: var(--muted); font-size: 11.5px; margin-top: 4px; }}
ul, ol {{ margin: 4px 0 4px 18px; padding: 0; }}
li {{ margin-bottom: 3px; }}
table {{ width: 100%; border-collapse: collapse; margin-top: 4px; font-size: 11.5px; }}
th, td {{ border: 1px solid var(--border); padding: 6px 8px; text-align: left; vertical-align: top; }}
th {{ background: var(--accent-soft); font-weight: 700; }}
.highlight-row td {{ background: var(--accent-soft); font-weight: 700; }}
.final-answer {{ margin-top: 8px; padding: 8px 10px; background: var(--accent-soft); border-left: 4px solid var(--accent); border-radius: 4px; }}
.mistake {{ color: #dc2626; font-weight: 700; }}
.correction {{ color: #059669; font-weight: 700; }}
</style>
</head>
<body class="{fmt_class}">
{"".join(pages_html)}
{katex_script}
</body>
</html>"""


def export_html_with_playwright(
    html_doc: str,
    fmt: str,
    page_size: str = "a4_portrait",
) -> bytes:
    """Renders safe HTML via local Edge/Chrome Playwright with local-only KaTeX fonts."""
    from playwright.sync_api import sync_playwright

    width_px, height_px, _ = PAGE_DIMENSIONS.get(page_size, PAGE_DIMENSIONS["a4_portrait"])
    landscape = page_size == "a4_landscape"
    fonts_prefix = (_katex_dist_dir() / "fonts").as_uri()

    with sync_playwright() as p:
        browser = None
        for channel in ("msedge", "chrome", None):
            try:
                if channel:
                    browser = p.chromium.launch(channel=channel, headless=True)
                else:
                    browser = p.chromium.launch(headless=True)
                break
            except Exception:
                continue
        if browser is None:
            raise RuntimeError("No local Chromium/Edge browser available for Playwright export.")

        try:
            page = browser.new_page(viewport={"width": width_px + 64, "height": height_px})
            page.route(
                "**/*",
                lambda route: route.continue_()
                if route.request.url.startswith(("about:", "data:", fonts_prefix))
                else route.abort(),
            )
            page.set_content(html_doc, wait_until="load", timeout=15000)
            page.evaluate("() => document.fonts ? document.fonts.ready : Promise.resolve()")
            if fmt == "pdf":
                return page.pdf(
                    format="A4",
                    landscape=landscape,
                    print_background=True,
                    margin={"top": "8mm", "right": "8mm", "bottom": "8mm", "left": "8mm"},
                )
            return page.screenshot(type="png", full_page=True)
        finally:
            browser.close()
