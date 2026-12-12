#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""

cd /var/www/rodokmen/

BATCH generator: create interactive static HTML family trees.

NO ARGUMENTS.

Input:
  ./xmls/
    - DATA.xml  (master database: jm, pr, info, nar, um, ht)
    - one or more relationship XML files (e.g. podhorsky.xml, rodokF.xml)

Output:
  ./pages/
    - <relationship_stem>.html

Rules:
- DATA.xml is essential and is the ONLY required source for person details.
- Relationship XML defines only relationships via IDs:
    <pot id="X"> ... <druh id="Y"/> ... <pot id="child"/> ...
  <druh> is the spouse of its parent <pot>.
- Any attributes in relationship XML are optional overrides.

UI features in each output HTML:
- Pan (drag background / one finger)
- Pinch-zoom (two fingers) + wheel + buttons
- Delete node + its children (removes subtree from view)
- Refresh button restores the full tree

Mobile friendliness + performance:
- requestAnimationFrame throttling for transforms
- translate3d() compositing
- reduced paint on small screens (no shadows/connector lines/grid)
- content-visibility for large subtrees

Optional photos:
  Put images into ./images/<id>.jpg (or extend IMG_EXTS).
  Missing image => initials.
"""

from __future__ import annotations

import sys
import html
import re
from dataclasses import dataclass, field
from pathlib import Path
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parent
XMLS_DIR = ROOT / "xmls"
PAGES_DIR = ROOT / "pages"
IMAGES_DIR = ROOT / "images"

IMG_EXTS = (".jpg", ".jpeg", ".png", ".webp")


# -----------------------------
# Data parsing
# -----------------------------

def load_master_data(data_xml: Path) -> dict[str, dict[str, str]]:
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


@dataclass
class RelNode:
    pid: str
    ov: dict[str, str] = field(default_factory=dict)
    spid: str | None = None
    sov: dict[str, str] = field(default_factory=dict)
    children: list["RelNode"] = field(default_factory=list)


def _overrides(elem: ET.Element) -> dict[str, str]:
    return {k: (v or "").strip() for k, v in elem.attrib.items()}


def parse_relationship(rel_xml: Path) -> list[RelNode]:
    root = ET.parse(rel_xml).getroot()

    def parse_pot(elem: ET.Element) -> RelNode:
        node = RelNode(pid=(elem.get("id") or "").strip(), ov=_overrides(elem))
        spouse = elem.find("druh")
        if spouse is not None:
            node.spid = (spouse.get("id") or "").strip()
            node.sov = _overrides(spouse)
        node.children = [parse_pot(ch) for ch in elem.findall("pot")]
        return node

    return [parse_pot(p) for p in root.findall("pot")]


def collect_person_ids(forest: list[RelNode]) -> set[str]:
    """Collect unique person IDs (including spouses) present in one relationship forest."""
    ids: set[str] = set()

    def walk(n: RelNode) -> None:
        if n.pid:
            ids.add(n.pid)
        if n.spid:
            ids.add(n.spid)
        for ch in n.children:
            walk(ch)

    for root in forest:
        walk(root)
    return ids


# -----------------------------
# Formatting helpers
# -----------------------------

def merged(master: dict[str, dict[str, str]], pid: str, ov: dict[str, str]) -> dict[str, str]:
    base = master.get(pid, {"id": pid, "jm": "", "pr": "", "info": "", "nar": "", "um": "", "ht": ""})
    m = dict(base)
    for k, v in ov.items():
        if k in m and v:
            m[k] = v
    # fallback for IDs not in DATA.xml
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
        href = html.escape(f"../stranky/{ht}")
        return f'<a href="{href}">{html.escape(label)}</a>'
    return html.escape(label)


def find_image_src(pid: str, images_dir: Path) -> str:
    if not pid:
        return ""
    for ext in IMG_EXTS:
        cand = images_dir / f"{pid}{ext}"
        if cand.exists():
            return cand.as_posix()
    # allow a placeholder if you keep one
    placeholder = images_dir / "placeholder.jpg"
    return placeholder.as_posix() if placeholder.exists() else ""


# -----------------------------
# HTML render
# -----------------------------

def render_card(p: dict[str, str], images_dir: Path, extra: str = "") -> str:
    nm = display_name(p)
    pid = p.get("id", "")
    img = find_image_src(pid, images_dir)
    img_rel = f"../images/{Path(img).name}" if img else ""
    ini = initials(nm)
    dates = date_str(p)

    # Use explicit width/height to reduce layout shifts & decoding work.
    img_html = (
        f'<img src="{html.escape(img_rel)}" alt="" loading="lazy" decoding="async" width="56" height="56" />'
        if img_rel else ""
    )

    return (
        f'<div class="card {extra}" data-id="{html.escape(pid)}">'
        f'  <div class="topbar"></div>'
        f'  <div class="avatar" title="{html.escape(nm)}">'
        f'    {img_html}'
        f'    <span class="initials">{html.escape(ini)}</span>'
        f'  </div>'
        f'  <div class="txt">'
        f'    <div class="name">{linkify(p, nm.upper())}</div>'
        f'    <div class="subtitle">{html.escape(dates)}</div>'
        f'  </div>'
        f'</div>'
    )


def render_person_inline(p: dict[str, str], images_dir: Path, variant: str = "primary") -> str:
    """Small person block used inside couple card (horizontal, space-saving)."""
    nm = display_name(p)
    pid = p.get("id", "")
    img = find_image_src(pid, images_dir)
    img_rel = f"../images/{Path(img).name}" if img else ""
    ini = initials(nm)
    dates = date_str(p)

    img_html = (
        f'<img src="{html.escape(img_rel)}" alt="" loading="lazy" decoding="async" width="32" height="32" />'
        if img_rel else ""
    )

    return (
        f'<div class="personMini {variant}" data-id="{html.escape(pid)}">'
        f'  <div class="avatar" title="{html.escape(nm)}">'
        f'    {img_html}'
        f'    <span class="initials">{html.escape(ini)}</span>'
        f'  </div>'
        f'  <div class="txt">'
        f'    <div class="name">{linkify(p, nm.upper())}</div>'
        f'    <div class="subtitle">{html.escape(dates)}</div>'
        f'  </div>'
        f'</div>'
    )


def render_couple(node: RelNode, master: dict[str, dict[str, str]], images_dir: Path) -> str:
    """Render descendant + spouse in ONE card, separated by a "+" sign."""
    p = merged(master, node.pid, node.ov)
    left = render_person_inline(p, images_dir, "primary")

    if node.spid:
        s = merged(master, node.spid, node.sov)
        right = render_person_inline(s, images_dir, "spouse")
        return (
            '<div class="card coupleCard">'
            '  <div class="pairInline">'
            f'    {left}'
            '    <div class="plus" aria-hidden="true">+</div>'
            f'    {right}'
            '  </div>'
            '</div>'
        )

    return f'<div class="card coupleCard"><div class="pairInline">{left}</div></div>'


def render_tree(node: RelNode, master: dict[str, dict[str, str]], images_dir: Path) -> str:
    """Render a nested <ul>/<li> tree.

    Each <li.branch> gets data-key=node.pid so JS can address nodes for
    focusing/hiding and URL state (static site, no backend).
    """
    node_html = render_couple(node, master, images_dir)
    key = html.escape(node.pid)

    # One extra control per node: focus/solo (keep only ancestors + descendants)
    focus_btn = '<button class="focus" type="button" aria-label="Focus branch" title="Přímá linie">↕</button>'

    if node.children:
        kids = "".join(render_tree(c, master, images_dir) for c in node.children)
        return (
            f'<li class="branch has-children" data-key="{key}">' 
            '  <div class="node">'
            f'    {node_html}'
            '    <div class="nodeBtns">'
            f'      {focus_btn}'
            '      <button class="del" type="button" aria-label="Delete subtree" title="Delete node and children">✕</button>'
            '    </div>'
            '  </div>'
            f'  <ul class="children">{kids}</ul>'
            '</li>'
        )

    return (
        f'<li class="branch" data-key="{key}">' 
        '  <div class="node">'
        f'    {node_html}'
        '    <div class="nodeBtns">'
        f'      {focus_btn}'
        '      <button class="del" type="button" aria-label="Delete node" title="Delete node">✕</button>'
        '    </div>'
        '  </div>'
        '</li>'
    )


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
  }
  html, body { height: 100%; }
  body {
    margin: 0;
    font-family: system-ui, -apple-system, Segoe UI, Roboto, Arial, sans-serif;
    color: var(--text);
    background-color: #f5f5f5;
    overflow: hidden; /* stage handles gestures */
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
    touch-action: none;            /* smooth pointer events on mobile */
    overscroll-behavior: none;     /* avoid rubber-banding */
  }
  .stage:active { cursor: grabbing; }

  .canvas {
    transform-origin: 0 0;
    will-change: transform;
    transform: translate3d(0,0,0);
    padding: 30px 40px 60px;
    width: max-content;
    contain: layout paint;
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
    border-radius: 10px;
    padding: 10px 12px;
    min-width: 44px;
    min-height: 44px;
    box-shadow: 0 2px 8px rgba(0,0,0,.15);
    background: #fff;
    font-size: 16px;
    cursor: pointer;
    touch-action: manipulation;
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

  /* Large-tree performance: skip rendering offscreen subtrees */
  li.branch {
    transition: opacity 180ms ease, transform 180ms ease;
    content-visibility: auto;
    contain-intrinsic-size: 360px 240px;
  }
  li.branch.removing {
    opacity: 0;
    transform: translateY(-6px);
  }

  .node { position: relative; display: inline-block; }

  /* Delete button */
  .del {
    width: 30px;
    height: 30px;
    border-radius: 999px;
    border: 0;
    background: #fff;
    box-shadow: 0 2px 8px rgba(0,0,0,.18);
    cursor: pointer;
    font-weight: 800;
    line-height: 30px;
    padding: 0;
    user-select: none;
  }
  .del:hover { background: #ffecec; }

  .nodeBtns{
    position:absolute;
    top:-10px;
    right:-10px;
    display:flex;
    gap:6px;
    z-index:11;
  }

  /* Focus (solo) button */
  .focus {
    width: 30px;
    height: 30px;
    border-radius: 999px;
    border: 0;
    background: #fff;
    box-shadow: 0 2px 8px rgba(0,0,0,.18);
    cursor: pointer;
    font-weight: 900;
    line-height: 30px;
    padding: 0;
    user-select: none;
  }
  .focus:hover { background: #eef6ff; }
  .focus.active { outline: 2px solid rgba(25,118,210,.45); }

  /* Hide branches when focusing */
  li.branch.hidden { display: none !important; }


  /* Couple */
  .couple { display: block; }



  /* Compact couple: one card with "+" between partners */
  .card.coupleCard {
    width: 240px;
    padding: 8px 10px;
    display: block;
  }
  .pairInline {
    display: flex;
    gap: 6px;
    flex-direction: column;
  }
  .plus {
    font-size: 18px;
    font-weight: 800;
    color: #666;
    line-height: 1;
    user-select: none;
    padding: 0 2px;
  }
  .personMini {
    display: grid;
    grid-template-columns: 36px 1fr;
    align-items: center;
    column-gap: 8px;
    min-width: 0;
    flex: 1 1 0;
  }
  .personMini.primary { border-left: 4px solid var(--accent); padding-left: 6px; }
  .personMini.spouse  { border-left: 4px solid #455a64; padding-left: 6px; }

  /* Card */
  .card {
    width: 260px;
    background: var(--card-bg);
    border-radius: 6px;
    box-shadow: var(--shadow);
    position: relative;
    display: grid;
    grid-template-columns: 72px 1fr;
    align-items: center;
    padding: 12px 14px 12px 10px;
    contain: layout paint style;
  }
  .card .topbar {
    position: absolute;
    top: 0; left: 0; right: 0;
    height: 5px;
    background: var(--accent);
    border-top-left-radius: 6px;
    border-top-right-radius: 6px;
  }
  .card.spouse .topbar { background: #455a64; }

  .avatar {
    width: 32px; height: 32px;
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

  .txt { text-align: left; margin-left:12px }
  .name {
    font-size: 11px;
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
    font-size: 11px;
    color: var(--text);
    line-height: 1.25;
    min-height: 18px;
  }

  .tree > ul > li { padding-top: 0; }
  .tree > ul::before { display: none; }

  /* Prevent text selection while panning */
  .panning * { user-select: none !important; }

  /* Mobile-friendly: reduce paint + fit better */
  @media (max-width: 768px) {
    :root { --shadow: none; }
    body { background-color: #fafafa; }
    .stage { background-image: none; }
    .canvas { padding: 18px 14px 44px; }

    /* Hide connector lines on small screens (big paint win) */
    .tree li::before,
    .tree li::after,
    .tree ul::before { display: none !important; }

    .couple { gap: 10px; flex-wrap: wrap; justify-content: center; }
    .card { width: 220px; box-shadow: none; }
    .card.coupleCard { width: 210px; }
    .plus { width: 100%; text-align: center; }
    .avatar { width: 48px; height: 48px; }
    .avatar img { width: 48px; height: 48px; }

    .del, .focus { width: 34px; height: 34px; line-height: 34px; }
    .toolbar { top: 8px; left: 8px; }
    .btn { border-radius: 12px; }
  }

  @media (prefers-reduced-motion: reduce) {
    li.branch { transition: none; }
  }
</style>
</head>
<body>
<div class="stage" id="stage">
  <div class="toolbar">
    <button class="btn" id="zoomIn" type="button" aria-label="Zoom in">＋</button>
    <button class="btn" id="zoomOut" type="button" aria-label="Zoom out">－</button>
    <button class="btn" id="reset" type="button">Reset zobrazení</button>
    <button class="btn" id="refresh" type="button">Obnovit strom</button>
</div>

  <div class="canvas" id="canvas">
    <div class="tree" id="treeRoot">
      <ul>
        @@FOREST@@
      </ul>
    </div>
  </div>
</div>

<script>
(function() {
  const stage = document.getElementById('stage');
  const canvas = document.getElementById('canvas');
  const treeRoot = document.getElementById('treeRoot');

  // ---- Pan + Zoom ----
  let scale = 1;
  let tx = 40;
  let ty = 40;

  const SCALE_MIN = 0.2;
  const SCALE_MAX = 3;

  let raf = 0;
  function applyTransform() {
    // translate3d triggers GPU compositing on most devices
    canvas.style.transform = `translate3d(${tx}px, ${ty}px, 0) scale(${scale})`;
  }
  function scheduleTransform() {
    if (raf) return;
    raf = requestAnimationFrame(() => {
      raf = 0;
      applyTransform();
      updateUrlState();
    });
  }
  function clampScale(s) {
    return Math.min(SCALE_MAX, Math.max(SCALE_MIN, s));
  }
  function resetView() {
    scale = 1;
    tx = 40;
    ty = 40;
    scheduleTransform();
  }
  applyTransform();

  function setScaleAt(nextScale, cx, cy) {
    const prev = scale;
    const next = clampScale(nextScale);
    scale = next;
    // keep point (cx,cy) stable while scaling
    tx = cx - (cx - tx) * (scale / prev);
    ty = cy - (cy - ty) * (scale / prev);
    scheduleTransform();
  }

  function zoomAt(factor, cx, cy) {
    setScaleAt(scale * factor, cx, cy);
  }

  document.getElementById('zoomIn').addEventListener('click', () => zoomAt(1.2, stage.clientWidth/2, stage.clientHeight/2));
  document.getElementById('zoomOut').addEventListener('click', () => zoomAt(1/1.2, stage.clientWidth/2, stage.clientHeight/2));
  document.getElementById('reset').addEventListener('click', resetView);

  stage.addEventListener('wheel', (e) => {
    e.preventDefault();
    const rect = stage.getBoundingClientRect();
    const cx = e.clientX - rect.left;
    const cy = e.clientY - rect.top;
    const factor = e.deltaY < 0 ? 1.12 : 1/1.12;
    zoomAt(factor, cx, cy);
  }, { passive: false });

  // ---- Pointer handling (pan + pinch) ----
  const pointers = new Map();
  let panning = false;
  let lastX = 0;
  let lastY = 0;

  let pinchStartDist = 0;
  let pinchStartScale = 1;

  function isInteractiveTarget(t) {
    return t.closest('a, button, input, textarea, select');
  }

  function dist(a, b) {
    const dx = a.x - b.x;
    const dy = a.y - b.y;
    return Math.hypot(dx, dy);
  }
  function midpoint(a, b) {
    return { x: (a.x + b.x) / 2, y: (a.y + b.y) / 2 };
  }

  stage.addEventListener('pointerdown', (e) => {
    // allow tapping links/buttons without panning
    if (isInteractiveTarget(e.target)) return;

    pointers.set(e.pointerId, { x: e.clientX, y: e.clientY });
    stage.setPointerCapture(e.pointerId);

    if (pointers.size === 1) {
      panning = true;
      lastX = e.clientX;
      lastY = e.clientY;
      stage.classList.add('panning');
    } else if (pointers.size === 2) {
      // start pinch
      panning = false;
      stage.classList.add('panning');
      const pts = Array.from(pointers.values());
      pinchStartDist = dist(pts[0], pts[1]);
      pinchStartScale = scale;
    }
  });

  stage.addEventListener('pointermove', (e) => {
    if (!pointers.has(e.pointerId)) return;
    pointers.set(e.pointerId, { x: e.clientX, y: e.clientY });

    if (pointers.size === 2) {
      const pts = Array.from(pointers.values());
      const d = dist(pts[0], pts[1]);
      if (pinchStartDist > 0) {
        const m = midpoint(pts[0], pts[1]);
        const next = pinchStartScale * (d / pinchStartDist);
        // zoom around the midpoint of the two fingers
        const rect = stage.getBoundingClientRect();
        setScaleAt(next, m.x - rect.left, m.y - rect.top);
      }
      return;
    }

    if (!panning) return;
    const dx = e.clientX - lastX;
    const dy = e.clientY - lastY;
    lastX = e.clientX;
    lastY = e.clientY;

    tx += dx;
    ty += dy;
    scheduleTransform();
  });

  function endPointer(e) {
    if (pointers.has(e.pointerId)) pointers.delete(e.pointerId);
    if (pointers.size === 0) {
      panning = false;
      stage.classList.remove('panning');
      pinchStartDist = 0;
    } else if (pointers.size === 1) {
      // after pinch end, allow panning with the remaining finger
      const only = Array.from(pointers.values())[0];
      panning = true;
      lastX = only.x;
      lastY = only.y;
      pinchStartDist = 0;
    }
  }
  stage.addEventListener('pointerup', endPointer);
  stage.addEventListener('pointercancel', endPointer);

  // ---- Tree init (delete buttons + avatar fallback) ----
  function initTree() {
    // avatar fallback
    treeRoot.querySelectorAll('.avatar img').forEach(img => {
      if (img.complete && img.naturalWidth > 0) {
        img.parentElement.classList.add('has-img');
        return;
      }
      img.addEventListener('load', () => img.parentElement.classList.add('has-img'), { once: true });
      img.addEventListener('error', () => { img.style.display = 'none'; }, { once: true });
    });

    // focus buttons
    treeRoot.querySelectorAll('button.focus').forEach(btn => {
      btn.addEventListener('click', (e) => {
        e.stopPropagation();
        const li = btn.closest('li.branch');
        if (!li) return;
        applyFocusTo(li);
      });
    });

    // delete buttons
    treeRoot.querySelectorAll('button.del').forEach(btn => {
      btn.addEventListener('click', (e) => {
        e.stopPropagation();
        const li = btn.closest('li.branch');
        if (!li) return;
        const key = li.getAttribute('data-key') || '';
        if (key) deletedKeys.add(key);
        li.classList.add('removing');
        window.setTimeout(() => { li.remove(); updateUrlState(); }, 190);
      });
    });
  }



  // ---- Focus (solo) feature ----
  // Keep only: target branch + its descendants + its ancestors.
  let focusKey = '';
  const deletedKeys = new Set();

  function allBranches() {
    return Array.from(treeRoot.querySelectorAll('li.branch'));
  }
  function branchByKey(key) {
    return treeRoot.querySelector(`li.branch[data-key="${CSS.escape(key)}"]`);
  }
  function parentBranch(li) {
    return li?.parentElement?.closest('li.branch') || null;
  }
  function markFocusButtons() {
    treeRoot.querySelectorAll('button.focus').forEach(b => b.classList.remove('active'));
    if (!focusKey) return;
    const li = branchByKey(focusKey);
    if (!li) return;
    const btn = li.querySelector(':scope > .node .focus');
    if (btn) btn.classList.add('active');
  }

  function clearFocus() {
    focusKey = '';
    allBranches().forEach(li => li.classList.remove('hidden'));
    markFocusButtons();
    updateUrlState();
  }

  function applyFocusTo(li) {
    if (!li) return;
    const key = li.getAttribute('data-key') || '';
    if (!key) return;

    // toggle behavior
    if (focusKey === key) {
      clearFocus();
      return;
    }

    focusKey = key;
    const keep = new Set();

    // descendants incl. itself
    keep.add(li);
    li.querySelectorAll('li.branch').forEach(x => keep.add(x));

    // ancestors
    let p = parentBranch(li);
    while (p) {
      keep.add(p);
      p = parentBranch(p);
    }

    // hide everything not in keep
    allBranches().forEach(x => {
      if (keep.has(x)) x.classList.remove('hidden');
      else x.classList.add('hidden');
    });

    markFocusButtons();
  }




  // keep a snapshot for refresh
  const initialTreeHTML = treeRoot.innerHTML;

  document.getElementById('refresh').addEventListener('click', () => {
    treeRoot.innerHTML = initialTreeHTML;
    initTree();
    resetView();
    // reapply state from URL after refresh
    applyStateFromUrl();
  });
initTree();
  applyStateFromUrl();
})();
</script>
</body>
</html>
"""


def build_html(forest: list[RelNode], title: str, master: dict[str, dict[str, str]], images_dir: Path) -> str:
    forest_html = "".join(render_tree(n, master, images_dir) for n in forest)
    return HTML_TEMPLATE.replace('@@TITLE@@', html.escape(title)).replace('@@FOREST@@', forest_html)


def generate_one(rel_xml: Path, master: dict[str, dict[str, str]], images_dir: Path, out_path: Path) -> set[str]:
    forest = parse_relationship(rel_xml)
    ids = collect_person_ids(forest)
    html_text = build_html(forest, f"Rodokmen – {rel_xml.stem}", master, images_dir)
    out_path.write_text(html_text, encoding='utf-8')
    return ids


def main() -> None:
    XMLS_DIR.mkdir(exist_ok=True)
    PAGES_DIR.mkdir(exist_ok=True)

    data_xml = XMLS_DIR / 'DATA.xml'
    if not data_xml.exists():
        # allow DATA.xml in root as fallback
        alt = ROOT / 'DATA.xml'
        if alt.exists():
            data_xml = alt
        else:
            raise SystemExit('DATA.xml not found. Put it in ./xmls/DATA.xml (preferred) or next to the script.')

    master = load_master_data(data_xml)

    rel_files = sorted([p for p in XMLS_DIR.glob('*.xml') if p.name.lower() != 'data.xml'])
    if not rel_files:
        print('No relationship XML files found in ./xmls (except DATA.xml).')
        return

    all_ids: set[str] = set()

    for rel in rel_files:
        out = PAGES_DIR / f"{rel.stem}.html"
        try:
            ids = generate_one(rel, master, IMAGES_DIR, out)
            all_ids |= ids
            print(f"Generated: {out.as_posix()} (persons: {len(ids)})")
        except Exception as e:
            print(f"ERROR generating {rel.name}: {e}", file=sys.stderr)

    print(f"Total unique persons across all family trees: {len(all_ids)}")


if __name__ == '__main__':
    main()
