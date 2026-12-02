"""Interactive map of Norfolk County District Court service areas, shaded by case outcome.

Self-contained HTML + SVG (no map tiles, no extra packages), drawn from:
- data/court_map.json: simplified service-area outlines (built by make_court_map.py)
- the court outcome chart (chart_06) in data/dashboard_data.json
"""
from __future__ import annotations

import json
from pathlib import Path

from core import Store

COURT_CHART = "chart_06"
MAP_FILE = Path(__file__).parent / "data" / "court_map.json"


def map_available(store: Store) -> bool:
    try:
        store.spec(COURT_CHART)
    except KeyError:
        return False
    return MAP_FILE.exists()


def court_map_html(store: Store, outcome: str | None = None) -> tuple[str, int]:
    geo = json.loads(MAP_FILE.read_text())
    sp = store.spec(COURT_CHART)
    sdenom = sp.get("sdenom") or {}
    courts = {}
    for s in sp["series"]:
        courts[s["name"]] = {"values": s.get("value") or s.get("values"),
                             "counts": s.get("count") or [], "total": sdenom.get(s["name"])}
    payload = {"outcomes": sp["categories"], "pick": outcome or sp["categories"][0],
               "courts": courts, "areas": geo["courts"], "source": geo["source"],
               "unit": sp.get("denomLabel") or "case-court pairs"}
    data = json.dumps(payload, ensure_ascii=False).replace("</", "<\\/")
    return TEMPLATE.replace("/*__DATA__*/null", data), 700


TEMPLATE = r"""<!doctype html><html><head><meta charset="utf-8">
<style>
:root{--paper:#FAF9F5;--ink:#192F36;--muted:#465A60;--rule:#C5CBC7;--scale2:#9CA8A7}
*{box-sizing:border-box}
body{margin:0;font-family:Inter,system-ui,-apple-system,"Segoe UI",sans-serif;color:var(--ink);background:transparent}
.map-root{background:var(--paper);border:1px solid #E6E3DA;border-radius:12px;padding:20px 22px 14px}
.kicker{margin:0 0 4px;font-size:11px;font-weight:700;letter-spacing:.06em;color:var(--muted)}
h3{margin:0 0 4px;font-family:Georgia,"DejaVu Serif","Times New Roman",serif;font-size:23px;font-weight:400;color:var(--ink);letter-spacing:-.01em}
.sub{margin:0 0 14px;font-size:13px;color:var(--muted)}
.pills{display:flex;flex-wrap:wrap;gap:6px;margin-bottom:10px}
.pills button{font:inherit;font-size:13px;font-weight:500;padding:5px 12px;border-radius:999px;border:1px solid var(--rule);background:transparent;color:var(--muted);cursor:pointer}
.pills button:hover{border-color:var(--ink);color:var(--ink)}
.pills button[aria-pressed="true"]{background:var(--ink);border-color:var(--ink);color:var(--paper);font-weight:600}
.wrap{display:flex;gap:18px;align-items:flex-start;flex-wrap:wrap}
svg.map{flex:1 1 540px;max-width:100%;height:auto;overflow:visible}
.area{stroke:var(--ink);stroke-width:1.1;stroke-linejoin:round;cursor:pointer}
.area.on{stroke-width:2.4}
.area:focus{outline:none}
.area:focus-visible{stroke-width:2.4}
.lift{pointer-events:none;stroke:var(--ink);stroke-width:1.2;stroke-linejoin:round;transform-box:fill-box;transform-origin:center;transform:scale(1);transition:transform .2s ease,filter .2s ease}
.lift.up{transform:scale(1.05);filter:drop-shadow(0 6px 8px rgba(25,47,54,.30))}
.leader{fill:none;stroke:var(--ink);stroke-width:1;stroke-linecap:round;stroke-linejoin:round;pointer-events:none}
.dot{fill:var(--ink);stroke:var(--paper);stroke-width:1.2;pointer-events:none}
.lbl{font-size:12px;font-weight:700;pointer-events:none;text-anchor:middle;paint-order:stroke;stroke-width:3px;stroke-linejoin:round;transition:font-size .2s ease}
.lbl .v{font-size:13.5px;font-weight:700}
.lbl .n{font-size:9.5px;font-weight:500}
.lbl.call{fill:var(--ink);stroke:var(--paper)}
.lbl.hot{font-size:13px}.lbl.hot .v{font-size:15px}
.scale text{font-size:10px;fill:var(--muted);text-anchor:middle}
@media (prefers-reduced-motion: reduce){.lift,.lbl{transition:none}}
.side{flex:0 1 230px;font-size:13px}
.legend{color:var(--ink);font-weight:600}
.legend .bar{height:12px;border-radius:2px;margin:6px 0 4px;border:1px solid rgba(25,47,54,.15)}
.legend .ends{display:flex;justify-content:space-between;color:var(--muted);font-size:12px;font-weight:400}
.nodata{display:flex;align-items:center;gap:8px;margin-top:10px;color:var(--muted);font-size:12px}
.nodata i{display:inline-block;width:16px;height:12px;border-radius:2px;border:1px solid var(--ink);background:repeating-linear-gradient(45deg,#ECE9E1 0 3px,#CFCBC1 3px 5px)}
.detail{margin-top:14px;padding-top:12px;border-top:1px solid var(--rule);min-height:120px}
.detail b{color:var(--ink);font-size:14px}
.detail .big{font-family:Georgia,"DejaVu Serif",serif;font-size:28px;color:var(--ink);margin:2px 0}
.detail p{margin:4px 0;color:var(--muted);line-height:1.45}
.key{display:flex;gap:22px;align-items:center;margin-top:12px;padding-top:10px;border-top:1px solid var(--rule);font-size:12px;color:var(--muted)}
.key span{display:inline-flex;align-items:center;gap:8px}
.key i{display:inline-block;width:22px;height:0;border-top:1.6px solid var(--ink)}
.key i.sh{width:16px;height:11px;border:1px solid var(--ink);border-radius:2px;background:linear-gradient(90deg,#DCE6F2,#1B365D)}
.foot{margin-top:8px;font-size:12px;color:var(--muted);line-height:1.45}
.tip{position:fixed;pointer-events:none;background:var(--ink);color:#F7F6F1;font-size:12px;line-height:1.45;padding:8px 10px;border-radius:6px;max-width:260px;display:none;z-index:5}
.tip b{font-size:13px}
</style></head><body>
<div class="map-root">
  <p class="kicker">NORFOLK COUNTY, MASSACHUSETTS</p>
  <h3>District court service areas</h3>
  <p class="sub">Share of case-court pairs with the selected outcome, by the District Court that serves each town. Point at an area for details.</p>
  <div class="pills" id="pills" role="group" aria-label="Outcome"></div>
  <div class="wrap">
    <svg class="map" id="map" role="img" aria-label="Map of Norfolk County District Court service areas shaded by outcome share"></svg>
    <div class="side">
      <div class="legend"><div id="ltitle"></div><div class="bar" id="lbar"></div><div class="ends"><span id="lmin"></span><span id="lmax"></span></div></div>
      <div class="nodata"><i></i>Milford District Court (Bellingham): not in this extract</div>
      <div class="detail" id="detail"><p>Point at or tap a service area to see its towns and numbers.</p></div>
    </div>
  </div>
  <div class="key"><span><i></i>Court service area</span><span><i class="sh"></i>Shaded by share of the selected outcome</span></div>
  <p class="foot">Unadjusted for case mix; a case-court pair can have several outcomes, so shares don’t add to 100%. Boundaries: <span id="src"></span>.</p>
</div>
<div class="tip" id="tip"></div>
<script>
const DATA = /*__DATA__*/null;
const RAMP = ["#DCE6F2","#AFC5E3","#7FA0CF","#4E77B1","#2A548C","#1B365D"];
const svgNS = "http://www.w3.org/2000/svg";
let pick = DATA.pick, pinned = null;
const fmt = n => n == null ? "–" : n.toLocaleString("en-US");
const pct = v => v == null ? "–" : (Math.round(v * 10) / 10).toFixed(1) + "%";
const towns = n => n + (n === 1 ? " town" : " towns");
function el(tag, attrs, parent){ const n = document.createElementNS(svgNS, tag);
  for (const k in attrs || {}) n.setAttribute(k, attrs[k]); if (parent) parent.appendChild(n); return n; }

// projection: equirectangular, scaled by cos(latitude) so shapes aren't stretched.
// Wide side margins leave room for the callout labels.
let minX=1e9,maxX=-1e9,minY=1e9,maxY=-1e9;
DATA.areas.forEach(a => a.polygons.forEach(p => p[0].forEach(([x,y]) => {
  minX=Math.min(minX,x);maxX=Math.max(maxX,x);minY=Math.min(minY,y);maxY=Math.max(maxY,y);})));
const k = Math.cos(((minY+maxY)/2) * Math.PI / 180);
const W = 640, PL = 118, PR = 70, PT = 58, PB = 44;
const s = (W - PL - PR) / ((maxX - minX) * k), H = Math.round((maxY - minY) * s + PT + PB);
const px = x => PL + (x - minX) * k * s, py = y => PT + (maxY - y) * s;
const svg = document.getElementById("map");
svg.setAttribute("viewBox", `0 0 ${W} ${H}`);

function ringArea(r){let a=0;for(let i=0;i<r.length;i++){const[x1,y1]=r[i],[x2,y2]=r[(i+1)%r.length];a+=x1*y2-x2*y1;}return a/2;}
function centroid(r){let a=0,cx=0,cy=0;for(let i=0;i<r.length;i++){const[x1,y1]=r[i],[x2,y2]=r[(i+1)%r.length];const f=x1*y2-x2*y1;a+=f;cx+=(x1+x2)*f;cy+=(y1+y2)*f;}a/=2;return[cx/(6*a),cy/(6*a)];}
const P = ([x, y]) => [px(x), py(y)];

const shapes = {};
const areasLayer = el("g", {}, svg);
DATA.areas.forEach(a => {
  const d = a.polygons.map(p => p.map(r => "M" + r.map(([x,y]) => px(x).toFixed(1)+","+py(y).toFixed(1)).join("L") + "Z").join("")).join("");
  const path = el("path", {d, class:"area", "fill-rule":"evenodd", tabindex:"0"}, areasLayer);
  const rings = a.polygons.map(p => p[0]).sort((p, q) => Math.abs(ringArea(q)) - Math.abs(ringArea(p)));
  const [cx, cy] = P(centroid(rings[0]));
  shapes[a.court] = {area: a, path, cx, cy, rings};
  path.addEventListener("mouseenter", () => lift(a.court));
  path.addEventListener("focus", () => lift(a.court));
  path.addEventListener("blur", drop);
  path.addEventListener("mousemove", e => showTip(a, e));
  path.addEventListener("mouseleave", () => { hideTip(); drop(); });
  path.addEventListener("click", () => { pinned = pinned === a.court ? null : a.court; render(); });
  path.addEventListener("keydown", e => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); pinned = pinned === a.court ? null : a.court; render(); } });
});
const defs = el("defs", {});
defs.innerHTML = '<pattern id="hatch" width="6" height="6" patternUnits="userSpaceOnUse" patternTransform="rotate(45)"><rect width="6" height="6" fill="#ECE9E1"/><rect width="2" height="6" fill="#CFCBC1"/></pattern>';
svg.prepend(defs);
// raised copy of the hovered area: above the areas, below leaders and labels.
// It ignores the mouse, so the area underneath keeps its tooltip and click.
const liftLayer = el("g", {}, svg);
const leaders = el("g", {}, svg);
const labels = el("g", {}, svg);
const labelFor = {};
let hovered = null;

// Callouts, like the reference map: small or detached areas get a label outside with a leader line.
// pos(anchor) gives the label point, its alignment and the leader's bend points.
const CALLOUTS = {
  Brookline: {pos: ([x, y]) => ({lx: x - 48, ly: y - 42, align: "end", bends: [[x - 22, y - 30], [x - 42, y - 30]]})},
  Milford:   {pos: ([x, y]) => ({lx: 8, ly: y - 150, align: "start", bends: [[40, y - 34], [40, y - 88]]})},
};
function anchorOf(court){ const sh = shapes[court]; return sh ? [sh.cx, sh.cy] : null; }
// Cohasset: Quincy's largest detached piece (second-largest ring), labelled below it.
function cohassetAnchor(){
  const q = shapes.Quincy; if (!q || q.rings.length < 2) return null;
  return P(centroid(q.rings[1]));
}
function drawLeader(anchor, bends){
  el("polyline", {class:"leader", points: [anchor, ...bends].map(p => p.join(",")).join(" ")}, leaders);
  el("circle", {class:"dot", cx: anchor[0], cy: anchor[1], r: 2.6}, leaders);
}
// leaders don't change with the outcome, so draw them once
Object.entries(CALLOUTS).forEach(([court, c]) => { const a = anchorOf(court); if (a){ c.at = c.pos(a); c.anchor = a; drawLeader(a, c.at.bends); } });
const coh = cohassetAnchor();
if (coh) drawLeader(coh, [[coh[0], coh[1] + 26]]);

// 5-mile scale bar, bottom right (1° of latitude ≈ 69.05 miles)
(function(){
  const half = 2.5 / 69.05 * s, x0 = W - PR - 2 * half + 30, y0 = H - 14;
  const g = el("g", {class:"scale"}, svg);
  el("line", {x1:x0, x2:x0 + half, y1:y0, y2:y0, stroke:"#192F36", "stroke-width":3}, g);
  el("line", {x1:x0 + half, x2:x0 + 2*half, y1:y0, y2:y0, stroke:"#9CA8A7", "stroke-width":3}, g);
  el("text", {x:x0, y:y0 - 6}, g).textContent = "0";
  el("text", {x:x0 + 2*half, y:y0 - 6}, g).textContent = "5 mi";
})();

function lift(court){
  drop();
  hovered = court;
  const c = shapes[court].path.cloneNode(false);
  c.removeAttribute("tabindex"); c.setAttribute("class", "lift");
  liftLayer.appendChild(c);
  requestAnimationFrame(() => c.classList.add("up"));
  if (labelFor[court]) labelFor[court].classList.add("hot");
}
function drop(){
  liftLayer.textContent = "";
  if (hovered && labelFor[hovered]) labelFor[hovered].classList.remove("hot");
  hovered = null;
}

function stats(court){
  const c = DATA.courts[court]; if (!c) return null;
  const i = DATA.outcomes.indexOf(pick);
  return {v: c.values[i], n: c.counts[i], total: c.total};
}
function scale(){
  const vals = Object.keys(DATA.courts).map(c => stats(c).v).filter(v => v != null);
  return {lo: Math.min(...vals), hi: Math.max(...vals)};
}
function colorFor(v, sc){
  if (v == null) return "url(#hatch)";
  const t = sc.hi === sc.lo ? 1 : (v - sc.lo) / (sc.hi - sc.lo);
  return RAMP[Math.min(RAMP.length - 1, Math.round(t * (RAMP.length - 1)))];
}
function ink(fill){ return ["#DCE6F2","#AFC5E3","#7FA0CF"].includes(fill) || fill.startsWith("url") ? "#192F36" : "#FFFFFF"; }

// one label: lines = [[text, class], ...]; first line is the court name
function label(x, y, align, lines, cls){
  const t = el("text", {class: "lbl " + (cls || ""), x, y}, labels);
  t.style.textAnchor = align;
  lines.forEach(([txt, c], i) => {
    const sp = el("tspan", {x, dy: i === 0 ? 0 : (c === "v" ? 15 : 12.5)}, t);
    if (c) sp.setAttribute("class", c);
    sp.textContent = txt;
  });
  return t;
}

function render(){
  document.querySelectorAll("#pills button").forEach(b => b.setAttribute("aria-pressed", String(b.dataset.o === pick)));
  const sc = scale();
  labels.textContent = "";
  Object.values(shapes).forEach(({area, path, cx, cy}) => {
    const st = stats(area.court), fill = colorFor(st && st.v, sc);
    path.setAttribute("fill", fill);
    path.classList.toggle("on", pinned === area.court);
    const n = area.towns.length;
    const c = CALLOUTS[area.court];
    let t;
    if (c && c.at){
      const lines = [[area.court]];
      if (st) lines.push([pct(st.v), "v"], [towns(n), "n"]);
      else if (area.court === "Milford") lines.push(["Bellingham is Milford’s", "n"], ["only Norfolk County town.", "n"], ["Not in this extract.", "n"]);
      else lines.push([towns(n), "n"]);
      t = label(c.at.lx, c.at.ly, c.at.align, lines, "call");
    } else {
      const lines = [[area.court]];
      if (st) lines.push([pct(st.v), "v"]);
      lines.push([towns(n), "n"]);
      t = label(cx, cy - 12, "middle", lines);
      t.style.fill = ink(fill);
      t.style.stroke = fill.startsWith("url") ? "#FAF9F5" : fill;   // halo matches the fill, like the reference
    }
    labelFor[area.court] = t;
  });
  if (coh) label(coh[0], coh[1] + 40, "middle", [["Cohasset"], ["Quincy District Court", "n"]], "call");
  if (hovered){ const h = hovered; lift(h); }       // keep the pop-out after switching outcome
  document.getElementById("ltitle").textContent = pick + " (% of " + DATA.unit + ")";
  document.getElementById("lbar").style.background = `linear-gradient(90deg, ${RAMP.join(",")})`;
  document.getElementById("lmin").textContent = pct(sc.lo);
  document.getElementById("lmax").textContent = pct(sc.hi);
  detail(pinned);
}
function detail(court){
  const box = document.getElementById("detail");
  if (!court){ box.innerHTML = "<p>Point at or tap a service area to see its towns and numbers.</p>"; return; }
  const a = shapes[court].area, st = stats(court);
  box.innerHTML = `<b>${a.court_name}</b>` +
    (st ? `<div class="big">${pct(st.v)}</div><p>${fmt(st.n)} of ${fmt(st.total)} ${DATA.unit} had “${pick}”.</p>`
        : `<p>No cases from this court in the extract.</p>`) +
    `<p><b style="font-size:12px;color:#465A60">Towns served</b><br>${a.towns.join(", ")}</p>`;
}
const tip = document.getElementById("tip");
function showTip(a, e){
  const st = stats(a.court);
  tip.innerHTML = `<b>${a.court_name}</b><br>` + (st ? `${pick}: ${pct(st.v)} (${fmt(st.n)} of ${fmt(st.total)})` : "Not in this extract") +
    `<br><span style="opacity:.8">${a.towns.join(", ")}</span>`;
  tip.style.display = "block";
  const x = Math.min(e.clientX + 14, window.innerWidth - 270), y = Math.min(e.clientY + 14, window.innerHeight - 90);
  tip.style.left = x + "px"; tip.style.top = y + "px";
}
function hideTip(){ tip.style.display = "none"; }

const pills = document.getElementById("pills");
DATA.outcomes.forEach(o => {
  const b = document.createElement("button"); b.type = "button"; b.textContent = o; b.dataset.o = o;
  b.addEventListener("click", () => { pick = o; render(); });
  pills.appendChild(b);
});
document.getElementById("src").textContent = DATA.source;
render();

// fit the frame in the Streamlit page to the card (skips while the tab is hidden)
function fit(){ const r = document.querySelector('.map-root'); if (!r || !window.frameElement) return;
  const h = Math.ceil(r.getBoundingClientRect().height); if (h < 50) return;
  window.frameElement.style.height = (h + 8) + 'px'; window.frameElement.height = h + 8; }
window.addEventListener('load', fit); setTimeout(fit, 200); setTimeout(fit, 800);
if (window.ResizeObserver){ const ro = new ResizeObserver(fit); ro.observe(document.querySelector('.map-root')); ro.observe(document.body); }
</script></body></html>"""
