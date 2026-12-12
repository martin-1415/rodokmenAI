#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""rodok_orgchart_interactive_final.py

Generate a single, static HTML file showing an org-chart style family tree.

✅ Requirements implemented:
- DATA.xml is the MASTER source of truth for: name (jm/pr or info), birth/death (nar/um), and link (ht).
- Relationship XML (e.g., podhorsky.xml, rodokF.xml) is used ONLY for relationships:
    <pot id="..."> ... children <pot> ... and spouse as nested <druh id="...">.
- Static HTML output with:
  - pan (drag background)
  - zoom (wheel + buttons)
  - collapse/expand branches (per node + collapse/expand all)
  - animated collapse/expand with SLOWER EXPAND than collapse
  - when collapsed, subtree is removed from layout (display:none after animation) => remaining tree rebalances

Usage:
  python rodok_orgchart_interactive_final.py podhorsky.xml --data DATA.xml
  python rodok_orgchart_interactive_final.py rodokF.xml --data DATA.xml -o out.html
  python rodok_orgchart_interactive_final.py --all --data DATA.xml

Optional images:
  Put photos into ./images/<id>.jpg (or png/webp if you tweak IMG_EXTS).
  Missing image => initials in the avatar circle.

Output:
  <relationship_stem>_orgchart_interactive.html

"""

from __future__ import annotations

import argparse
import html
import re
from dataclasses import dataclass, field
from pathlib import Path
import xml.etree.ElementTree as ET

IMG_EXTS = (".jpg", ".jpeg", ".png", ".webp")


# -----------------------------
# Master data (DATA.xml)
# -----------------------------

def load_master_data(data_xml: Path) -> dict[str, dict[str, str]]:
    """Return mapping id -> {id, jm, pr, info, nar, um, ht}."""
    root = ET.parse(data_xml).getroot()  # expected <ID>
    master: dict[str, dict[str, str]] = {}

    for elem in list(root.findall("pot")) + list(root.findall("druh")):
        pid = (elem.get("id") or "").strip()
        if not pid:
            continue
        master[pid] = {
            "id": pid,
            "jm": (elem.get("jm") or "").strip(),
            "pr": (elem.get("pr") or "").strip(),
            "info": (elem.get("info") or "").strip(),
            "nar": (elem.get("nar") or "").strip(),
            "um": (elem.get("um") or "").strip(),
            "ht": (elem.get("ht") or "").strip(),
        }

    return master


# -----------------------------
# Relationship XML
# -----------------------------

@dataclass
class RelNode:
    pid: str
    ov: dict[str, str] = field(default_factory=dict)      # optional overrides
    spid: str | None = None
    sov: dict[str, str] = field(default_factory=dict)     # spouse overrides
    children: list["RelNode"] = field(default_factory=list)


def overrides(elem: ET.Element) -> dict[str, str]:
    return {k: (v or "").strip() for k, v in elem.attrib.items()}


def parse_relationship(rel_xml: Path) -> list[RelNode]:
    root = ET.parse(rel_xml).getroot()

    def parse_pot(elem: ET.Element) -> RelNode:
        node = RelNode(pid=(elem.get("id") or "").strip(), ov=overrides(elem))
        spouse = elem.find("druh")
        if spouse is not None:
            node.spid = (spouse.get("id") or "").strip()
            node.sov = overrides(spouse)
        node.children = [parse_pot(ch) for ch in elem.findall("pot")]
        return node

    return [parse_pot(p) for p in root.findall("pot")]


# -----------------------------
# Formatting helpers
# -----------------------------

def merged(master: dict[str, dict[str, str]], pid: str, ov: dict[str, str]) -> dict[str, str]:
    base = master.get(pid, {"id": pid, "jm": "", "pr": "", "info": "", "nar": "", "um": "", "ht": ""})
    m = dict(base)
    # Apply overrides only if non-empty
    for k, v in ov.items():
        if k in m and v:
            m[k] = v
    # If person not in master, allow relationship xml to fill gaps (fallback)
    if pid not in master:
        for k in ("jm", "pr", "info", "nar", "um", "ht"):
            if not m.get(k) and ov.get(k):
                m[k] = ov[k]
    return m


def display_name(p: dict[str, str]) -> str:
    if p.get("info"):
        return p["info"]
    full = (p.get("jm", "") + " " + p.get("pr", "")).strip()
    return full if full else (p.get("id") or "Unknown")


def date_str(p: dict[str, str]) -> str:
    nar = (p.get("nar") or "").strip()
    um = (p.get("um") or "").strip()
    if not nar and not um:
        return ""
    if nar and um:
        return f"({nar}–{um})"
    if nar:
        return f"({nar}–)"
    return f"(+{um})"


def initials(name: str) -> str:
    parts = [x for x in re.split(r"\s+", name.strip()) if x]
    if not parts:
        return "?"
    if len(parts) == 1:
        return parts[0][:2].upper()
    return (parts[0][0] + parts[-1][0]).upper()


def linkify(p: dict[str, str], label: str) -> str:
    ht = (p.get("ht") or "").strip()
    if ht:
        href = html.escape(f"./stranky/{ht}")
        return f'<a href="{href}">{html.escape(label)}</a>'
    return html.escape(label)


def find_image_src(pid: str, images_dir: Path) -> str:
    if not pid:
        return ""
    for ext in IMG_EXTS:
        cand = images_dir / f"{pid}{ext}"
        if cand.exists():
            return cand.as_posix()
    return (images_dir / f"{pid}.jpg").as_posix()


# -----------------------------
# HTML render
# -----------------------------

def render_card(p: dict[str, str], images_dir: Path, extra: str = "") -> str:
    nm = display_name(p)
    pid = p.get("id", "")
    img = find_image_src(pid, images_dir)

    return f"""
    <div class="card {extra}" data-id="{html.escape(pid)}">
      <div class="topbar"></div>
      <div class="avatar" title="{html.escape(nm)}">
        <img src="{html.escape(img)}" alt="" loading="lazy" />
        <span class="initials">{html.escape(initials(nm))}</span>
      </div>
      <div class="txt">
        <div class="name">{linkify(p, nm.upper())}</div>
        <div class="subtitle">{html.escape(date_str(p))}</div>
      </div>
    </div>
    """


def render_couple(node: RelNode, master: dict[str, dict[str, str]], images_dir: Path) -> str:
    p = merged(master, node.pid, node.ov)
    if node.spid:
        s = merged(master, node.spid, node.sov)
        return f'<div class="couple">{render_card(p, images_dir)}{render_card(s, images_dir, "spouse")}</div>'
    return render_card(p, images_dir)


def render_tree(node: RelNode, master: dict[str, dict[str, str]], images_dir: Path) -> str:
    node_html = render_couple(node, master, images_dir)
    if node.children:
        kids = "".join(render_tree(c, master, images_dir) for c in node.children)
        return (
            '<li class="branch has-children">'
            f'<div class="node">{node_html}<button class="toggle" type="button" aria-label="Collapse branch" title="Collapse/expand">−</button></div>'
            f'<ul class="children">{kids}</ul>'
            '</li>'
        )
    return '<li class="branch">' + f'<div class="node">{node_html}</div>' + '</li>'


HTML_TEMPLATE = r"""<!doctype html>
<html lang="cs">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width, initial-scale=1" />
<title>@@TITLE@@</title>
<style>
  :root {
    --line: #cfcfcf;
    --card-bg: #ffffff;
    --shadow: 0 2px 8px rgba(0,0,0,.12);
    --accent: #c62828;
    --text: #333;

    /* animation tuning */
    --dur-expand: 420ms;  /* slower expand */
    --dur-collapse: 220ms;
    --ease: cubic-bezier(.2,.8,.2,1);
  }

  html, body { height: 100%; }
  body {
    margin: 0;
    font-family: system-ui, -apple-system, Segoe UI, Roboto, Arial, sans-serif;
    color: var(--text);
    background-color: #f5f5f5;
  }

  /* Pan/zoom stage */
  .stage {
    position: relative;
    height: 100vh;
    width: 100vw;
    overflow: hidden;
    background-image:
      linear-gradient(to right, rgba(0,0,0,.04) 1px, transparent 1px),
      linear-gradient(to bottom, rgba(0,0,0,.04) 1px, transparent 1px);
    background-size: 24px 24px;
    cursor: grab;
  }
  .stage:active { cursor: grabbing; }

  .canvas {
    transform-origin: 0 0;
    will-change: transform;
    padding: 30px 40px 60px;
    min-width: 900px;
  }

  /* Toolbar */
  .toolbar {
    position: absolute;
    top: 12px;
    left: 12px;
    display: flex;
    gap: 8px;
    z-index: 50;
  }
  .btn {
    border: 0;
    border-radius: 8px;
    padding: 8px 10px;
    box-shadow: 0 2px 8px rgba(0,0,0,.15);
    background: #fff;
    font-size: 13px;
    cursor: pointer;
  }
  .btn:hover { background: #f3f3f3; }

  /* Tree layout */
  .tree ul {
    padding-top: 22px;
    position: relative;
    display: flex;
    justify-content: center;
    gap: 18px;
  }
  .tree li {
    list-style-type: none;
    text-align: center;
    position: relative;
    padding: 22px 10px 0 10px;
    display: flex;
    flex-direction: column;
    align-items: center;
  }

  /* Connectors */
  .tree li::before, .tree li::after {
    content: '';
    position: absolute;
    top: 0;
    right: 50%;
    border-top: 2px solid var(--line);
    width: 50%;
    height: 22px;
  }
  .tree li::after {
    right: auto;
    left: 50%;
    border-left: 2px solid var(--line);
  }
  .tree li:only-child::before, .tree li:only-child::after { display: none; }
  .tree li:only-child { padding-top: 0; }
  .tree li:first-child::before { border: 0; }
  .tree li:last-child::after { border: 0; }

  .tree ul::before {
    content: '';
    position: absolute;
    top: 0;
    left: 50%;
    border-left: 2px solid var(--line);
    width: 0;
    height: 22px;
  }

  /* Collapse/expand (animated) */
  .branch > ul.children {
    overflow: hidden;
    opacity: 1;
    transform: translateY(0);
    max-height: none; /* JS sets numeric height for animation */
    will-change: max-height, opacity, transform;
  }

  /* Helper classes to apply different speeds */
  .anim-expand {
    transition: max-height var(--dur-expand) var(--ease), opacity 220ms ease, transform 260ms ease;
  }
  .anim-collapse {
    transition: max-height var(--dur-collapse) ease, opacity 160ms ease, transform 200ms ease;
  }

  .branch.collapsed > ul.children {
    max-height: 0;
    opacity: 0;
    transform: translateY(-6px);
  }

  .node { position: relative; }
  .toggle {
    position: absolute;
    top: -10px;
    right: -10px;
    width: 24px;
    height: 24px;
    border-radius: 999px;
    border: 0;
    background: #fff;
    box-shadow: 0 2px 8px rgba(0,0,0,.18);
    cursor: pointer;
    font-weight: 700;
    line-height: 24px;
    padding: 0;
    z-index: 10;
    user-select: none;
  }
  .toggle:hover { background: #f3f3f3; }

  /* Couple */
  .couple {
    display: inline-flex;
    gap: 14px;
    align-items: stretch;
  }

  /* Card */
  .card {
    width: 260px;
    background: var(--card-bg);
    border-radius: 4px;
    box-shadow: var(--shadow);
    position: relative;
    display: grid;
    grid-template-columns: 72px 1fr;
    align-items: center;
    padding: 12px 14px 12px 10px;
  }
  .card .topbar {
    position: absolute;
    top: 0; left: 0; right: 0;
    height: 5px;
    background: var(--accent);
    border-top-left-radius: 4px;
    border-top-right-radius: 4px;
  }
  .card.spouse .topbar { background: #455a64; }

  .avatar {
    width: 56px; height: 56px;
    border-radius: 50%;
    overflow: hidden;
    background: #ddd;
    display: grid;
    place-items: center;
    margin-left: 6px;
    position: relative;
  }
  .avatar img { width: 100%; height: 100%; object-fit: cover; display: block; }
  .avatar .initials {
    position: absolute;
    font-weight: 700;
    color: #444;
    letter-spacing: .5px;
  }
  .avatar.has-img .initials { display: none; }

  .txt { text-align: left; }
  .name {
    font-size: 12px;
    letter-spacing: .7px;
    color: #666;
    margin-bottom: 4px;
    white-space: nowrap;
    overflow: hidden;
    text-overflow: ellipsis;
  }
  .name a { color: inherit; text-decoration: none; }
  .name a:hover { text-decoration: underline; }
  .subtitle {
    font-size: 13px;
    color: var(--text);
    line-height: 1.25;
    min-height: 18px;
  }

  .tree > ul > li { padding-top: 0; }
  .tree > ul::before { display: none; }

  /* Prevent text selection while panning */
  .panning * { user-select: none !important; }
</style>
</head>
<body>
<div class="stage" id="stage">
  <div class="toolbar">
    <button class="btn" id="zoomIn" type="button">＋</button>
    <button class="btn" id="zoomOut" type="button">－</button>
    <button class="btn" id="reset" type="button">Reset</button>
    <button class="btn" id="collapseAll" type="button">Collapse all</button>
    <button class="btn" id="expandAll" type="button">Expand all</button>
  </div>

  <div class="canvas" id="canvas">
    <div class="tree">
      <ul>
        @@FOREST@@
      </ul>
    </div>
  </div>
</div>

<script>
(function() {
  // --- Avatar fallback ---
  document.querySelectorAll('.avatar img').forEach(img => {
    img.addEventListener('load', () => img.parentElement.classList.add('has-img'));
    img.addEventListener('error', () => { img.style.display = 'none'; });
  });

  // --- Collapse / Expand (animated, slower expand) ---
  function setCollapsed(li, collapsed) {
    const ul = li.querySelector(':scope > ul.children');
    const btn = li.querySelector(':scope > .node > .toggle');

    if (!ul) {
      li.classList.toggle('collapsed', collapsed);
      if (btn) btn.textContent = collapsed ? '+' : '−';
      return;
    }

    // Remove any previous animation classes
    ul.classList.remove('anim-expand', 'anim-collapse');

    if (!collapsed) {
      // EXPAND
      // Ensure subtree participates in layout again (rebalance)
      ul.style.display = 'flex';
      // Start from 0
      li.classList.remove('collapsed');
      ul.classList.add('anim-expand');
      ul.style.opacity = '1';
      ul.style.transform = 'translateY(0)';
      ul.style.maxHeight = '0px';
      void ul.offsetHeight; // reflow

      // Animate to natural height
      ul.style.maxHeight = ul.scrollHeight + 'px';

      const onEnd = (e) => {
        if (e.propertyName !== 'max-height') return;
        ul.style.maxHeight = 'none';
        ul.classList.remove('anim-expand');
        ul.removeEventListener('transitionend', onEnd);
      };
      ul.addEventListener('transitionend', onEnd);

      if (btn) btn.textContent = '−';
      return;
    }

    // COLLAPSE
    ul.classList.add('anim-collapse');

    // If maxHeight is 'none', fix it to current height first
    if (!ul.style.maxHeight || ul.style.maxHeight === 'none') {
      ul.style.maxHeight = ul.scrollHeight + 'px';
    }

    void ul.offsetHeight; // reflow
    ul.style.maxHeight = '0px';
    ul.style.opacity = '0';
    ul.style.transform = 'translateY(-6px)';

    const onEnd = (e) => {
      if (e.propertyName !== 'max-height') return;
      // Remove from layout so siblings rebalance
      ul.style.display = 'none';
      ul.classList.remove('anim-collapse');
      ul.removeEventListener('transitionend', onEnd);
    };
    ul.addEventListener('transitionend', onEnd);

    li.classList.add('collapsed');
    if (btn) btn.textContent = '+';
  }

  // Wire toggles
  document.querySelectorAll('li.has-children > .node > .toggle').forEach(btn => {
    btn.addEventListener('click', (e) => {
      e.stopPropagation();
      const li = btn.closest('li');
      setCollapsed(li, !li.classList.contains('collapsed'));
    });
  });

  // Double click on a card toggles branch
  document.querySelectorAll('li.has-children > .node .card').forEach(card => {
    card.addEventListener('dblclick', (e) => {
      const li = card.closest('li');
      setCollapsed(li, !li.classList.contains('collapsed'));
      e.stopPropagation();
    });
  });

  // Collapse/expand all
  document.getElementById('collapseAll').addEventListener('click', () => {
    document.querySelectorAll('li.has-children').forEach(li => setCollapsed(li, true));
  });
  document.getElementById('expandAll').addEventListener('click', () => {
    document.querySelectorAll('li.has-children').forEach(li => setCollapsed(li, false));
  });

  // --- Pan + Zoom (no external libs) ---
  const stage = document.getElementById('stage');
  const canvas = document.getElementById('canvas');

  let scale = 1;
  let tx = 40;
  let ty = 40;

  function apply() {
    canvas.style.transform = `translate(${tx}px, ${ty}px) scale(${scale})`;
  }
  apply();

  function zoomAt(factor, cx, cy) {
    const prev = scale;
    const next = Math.min(3, Math.max(0.2, scale * factor));
    scale = next;
    tx = cx - (cx - tx) * (scale / prev);
    ty = cy - (cy - ty) * (scale / prev);
    apply();
  }

  document.getElementById('zoomIn').addEventListener('click', () => {
    zoomAt(1.2, stage.clientWidth/2, stage.clientHeight/2);
  });
  document.getElementById('zoomOut').addEventListener('click', () => {
    zoomAt(1/1.2, stage.clientWidth/2, stage.clientHeight/2);
  });
  document.getElementById('reset').addEventListener('click', () => {
    scale = 1; tx = 40; ty = 40; apply();
  });

  stage.addEventListener('wheel', (e) => {
    e.preventDefault();
    const rect = stage.getBoundingClientRect();
    const cx = e.clientX - rect.left;
    const cy = e.clientY - rect.top;
    const factor = e.deltaY < 0 ? 1.12 : 1/1.12;
    zoomAt(factor, cx, cy);
  }, { passive: false });

  let panning = false;
  let lastX = 0;
  let lastY = 0;

  function isInteractiveTarget(t) {
    return t.closest('a, button, input, textarea, select');
  }

  stage.addEventListener('pointerdown', (e) => {
    if (isInteractiveTarget(e.target)) return;
    panning = true;
    lastX = e.clientX;
    lastY = e.clientY;
    stage.classList.add('panning');
    stage.setPointerCapture(e.pointerId);
  });

  stage.addEventListener('pointermove', (e) => {
    if (!panning) return;
    const dx = e.clientX - lastX;
    const dy = e.clientY - lastY;
    lastX = e.clientX;
    lastY = e.clientY;
    tx += dx;
    ty += dy;
    apply();
  });

  stage.addEventListener('pointerup', () => {
    panning = false;
    stage.classList.remove('panning');
  });

  stage.addEventListener('pointercancel', () => {
    panning = false;
    stage.classList.remove('panning');
  });
})();
</script>
</body>
</html>
"""


def build_html(forest: list[RelNode], title: str, master: dict[str, dict[str, str]], images_dir: Path) -> str:
    forest_html = "".join(render_tree(n, master, images_dir) for n in forest)
    return HTML_TEMPLATE.replace('@@TITLE@@', html.escape(title)).replace('@@FOREST@@', forest_html)


def generate(rel_xml: Path, data_xml: Path, out_html: Path | None, images_dir: Path) -> Path:
    master = load_master_data(data_xml)
    forest = parse_relationship(rel_xml)
    html_text = build_html(forest, f"Rodokmen – {rel_xml.stem} (interactive)", master, images_dir)

    if out_html is None:
        out_html = rel_xml.with_name(f"{rel_xml.stem}.html")
    out_html.write_text(html_text, encoding='utf-8')
    return out_html


def main() -> None:
    ap = argparse.ArgumentParser(description='Generate interactive org-chart HTML from relationship XML + DATA.xml')
    ap.add_argument('xml', nargs='?', help='Relationship XML file (e.g., podhorsky.xml)')
    ap.add_argument('--data', default='DATA.xml', help='Master data XML (default: DATA.xml)')
    ap.add_argument('-o', '--output', help='Output HTML path')
    ap.add_argument('--all', action='store_true', help='Process all *.xml except DATA.xml using the same --data')
    ap.add_argument('--images', default='images', help='Directory with images named <id>.jpg')
    args = ap.parse_args()

    data_xml = Path(args.data)
    if not data_xml.exists():
        raise SystemExit(f"Master DATA.xml not found: {data_xml}")

    images_dir = Path(args.images)

    if args.all:
        for rel in sorted(Path('./xmls').glob('*.xml')):
            if rel.name.lower() == data_xml.name.lower():
                continue
            out = generate(rel, data_xml, None, images_dir)
            print(f"Generated: {out}")
        return

    if not args.xml:
        ap.error('Provide a relationship XML file or use --all')

    rel_xml = Path(args.xml)
    if not rel_xml.exists():
        raise SystemExit(f"Relationship XML not found: {rel_xml}")

    out_html = Path(args.output) if args.output else None
    out = generate(rel_xml, data_xml, out_html, images_dir)
    print(f"Generated: {out}")


if __name__ == '__main__':
    main()
