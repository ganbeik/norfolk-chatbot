"""Other chart types for the same data: lines, bars, dots, stacked, heatmap.

Lines / Bars / Dots / Stacked reuse the dashboard chart widget (same look, hover, legend,
Percent/Count switch and table) by switching its chart kind. Heatmap is drawn here in the
same style, with hover details and the Percent/Count switch.
"""
from __future__ import annotations

import json

from core import Store, year_index

# label -> widget chart kind (Bars depends on the chart: vertical for years, horizontal otherwise)
LABEL_OF_KIND = {"stacked": "Stacked", "grouped": "Bars", "barh": "Bars", "dot": "Dots", "line": "Lines"}


def view_options(spec: dict) -> list[str]:
    """Chart types that make sense for this chart; the chart's own type comes first."""
    if spec.get("kind") not in LABEL_OF_KIND:          # a chart type we don't remap (e.g. scatter)
        return []
    is_year = spec.get("isYear") in (True, "True")
    multi = len(spec["series"]) > 1
    opts = [LABEL_OF_KIND[spec["kind"]]]
    for label in (["Lines"] if is_year else []) + ["Bars", "Dots"] + (["Heatmap"] if multi else []):
        if label not in opts:
            opts.append(label)
    return opts


def kind_for(spec: dict, label: str | None) -> str | None:
    """Widget chart kind for a picked label (None = the chart's own kind)."""
    if not label or label == LABEL_OF_KIND.get(spec.get("kind")):
        return None
    is_year = spec.get("isYear") in (True, "True")
    return {"Lines": "line", "Dots": "dot", "Stacked": "stacked",
            "Bars": "grouped" if is_year else "barh"}.get(label)


def heatmap_html(store: Store, chart_id: str, from_year=None, to_year=None, series=None) -> tuple[str, int]:
    spec = store.spec(chart_id)
    idx = year_index(spec, from_year, to_year)
    keep = set(series) if series else None
    rows = [s for s in spec["series"] if not keep or s["name"] in keep]
    denom, sdenom = spec.get("denom"), spec.get("sdenom") or {}
    payload = {
        "title": spec.get("title", ""), "meta": spec.get("meta", ""),
        "isPct": spec.get("unit") == "pct", "unit": spec.get("denomLabel") or "records",
        "catLabel": spec.get("catLabel") or ("" if not spec.get("isYear") else "Year"),
        "cols": [str(spec["categories"][i]) for i in idx],
        "rows": [s["name"] for s in rows],
        "val": [[s["value"][i] for i in idx] for s in rows],
        "cnt": [[(s.get("count") or [None] * len(spec["categories"]))[i] for i in idx] for s in rows],
        "den": [[(sdenom.get(s["name"]) if s["name"] in sdenom else
                  (denom[i] if isinstance(denom, list) else None)) for i in idx] for s in rows],
    }
    data = json.dumps(payload, ensure_ascii=False).replace("</", "<\\/")
    height = 120 + 34 * len(rows)
    return HEATMAP_TEMPLATE.replace("/*__DATA__*/null", data), height


HEATMAP_TEMPLATE = r"""<!doctype html><html><head><meta charset="utf-8"><style>
*{box-sizing:border-box}
body{margin:0;font-family:Inter,system-ui,-apple-system,"Segoe UI",Roboto,sans-serif;color:#0b0b0b;background:#fff}
.viz-root{border:1px solid #e6e4df;border-radius:12px;padding:16px 18px 14px;position:relative}
.head{display:flex;justify-content:space-between;gap:12px;align-items:flex-start}
.title{font-weight:600;font-size:15px;line-height:1.35}
.meta{color:#6b6a66;font-size:12px;margin-top:3px;line-height:1.4}
.seg{display:flex;border:1px solid #e6e4df;border-radius:8px;overflow:hidden;flex:none}
.seg button{border:0;background:#fff;font:inherit;font-size:12px;padding:5px 10px;cursor:pointer;color:#3d3d3a}
.seg button.on{background:#f1f0ed;font-weight:600;color:#0b0b0b}
.grid{display:grid;gap:3px;margin-top:14px;align-items:center}
.ch{font-size:11px;color:#6b6a66;text-align:center;padding-bottom:2px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.rh{font-size:12px;color:#3d3d3a;padding-right:8px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.cell{height:30px;border-radius:4px;display:flex;align-items:center;justify-content:center;font-size:11px;
  font-variant-numeric:tabular-nums;cursor:default;transition:opacity .12s,box-shadow .12s}
.cell.na{background:repeating-linear-gradient(45deg,#f4f3f0 0 4px,#fff 4px 8px);color:#a9a7a0}
.grid.hov .cell{opacity:.45}.grid.hov .cell.hi,.grid.hov .cell.line{opacity:1}
.cell.hi{box-shadow:0 0 0 2px #0b0b0b inset}
.scale{display:flex;align-items:center;gap:8px;margin-top:12px;font-size:11px;color:#6b6a66}
.bar{height:8px;width:160px;border-radius:4px;background:linear-gradient(90deg,#F1F5FA,#A9C0DC,#36598C,#1B365D)}
.tip{position:absolute;pointer-events:none;background:#fff;border:1px solid #d9d7d0;border-radius:8px;
  padding:8px 10px;font-size:12px;line-height:1.45;box-shadow:0 4px 14px rgba(0,0,0,.08);display:none;z-index:5;max-width:260px}
.tip b.v{font-size:15px}
.tip .s{color:#6b6a66}
</style></head><body><div class="viz-root" id="root"></div><script>
const D = /*__DATA__*/null;
let mode = D.isPct ? "pct" : "count";
const hasCounts = D.cnt.some(r => r.some(c => c !== null && c !== undefined));
const ramp = ["#F1F5FA","#DCE6F2","#A9C0DC","#6B8FBF","#36598C","#1B365D"];
function hex(h){return [1,3,5].map(i=>parseInt(h.slice(i,i+2),16))}
function mix(t){t=Math.max(0,Math.min(1,t));const p=t*(ramp.length-1),i=Math.min(ramp.length-2,Math.floor(p)),f=p-i;
  const a=hex(ramp[i]),b=hex(ramp[i+1]);return "rgb("+a.map((x,k)=>Math.round(x+(b[k]-x)*f)).join(",")+")"}
const fmtN = v => Math.round(v).toLocaleString("en-US");
const fmt = v => v===null||v===undefined ? "–" : (mode==="pct" ? (v<10?v.toFixed(1):v.toFixed(0))+"%" : fmtN(v));
const esc = s => String(s).replace(/[&<>"]/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}[c]));
function draw(){
  const M = mode==="pct" ? D.val : D.cnt;
  const all = M.flat().filter(v => v!==null && v!==undefined);
  const max = Math.max(1e-9, ...all);
  const root = document.getElementById("root");
  const seg = (D.isPct && hasCounts) ? `<div class="seg"><button data-m="pct" class="${mode==="pct"?"on":""}">Percent</button><button data-m="count" class="${mode==="count"?"on":""}">Count</button></div>` : "";
  let g = `<div class="head"><div><div class="title">${esc(D.title)}</div>${D.meta?`<div class="meta">${esc(D.meta)}</div>`:""}</div>${seg}</div>`;
  const lw = Math.min(190, 20 + Math.max(...D.rows.map(r => r.length)) * 6.8);
  g += `<div class="grid" id="g" style="grid-template-columns:${lw}px repeat(${D.cols.length},minmax(0,1fr))"><div></div>`;
  D.cols.forEach(c => g += `<div class="ch" title="${esc(c)}">${esc(c)}</div>`);
  D.rows.forEach((r, ri) => {
    g += `<div class="rh" title="${esc(r)}">${esc(r)}</div>`;
    D.cols.forEach((c, ci) => {
      const v = M[ri][ci];
      if (v===null||v===undefined){ g += `<div class="cell na" data-r="${ri}" data-c="${ci}">–</div>`; return; }
      const t = v / max;
      g += `<div class="cell" data-r="${ri}" data-c="${ci}" style="background:${mix(t)};color:${t>.5?"#fff":"#0b0b0b"}">${fmt(v)}</div>`;
    });
  });
  g += `</div><div class="scale"><span>${fmt(0)}</span><div class="bar"></div><span>${fmt(max)}</span><span>· point at a cell for details</span></div><div class="tip" id="tip"></div>`;
  root.innerHTML = g;
  root.querySelectorAll(".seg button").forEach(b => b.onclick = () => { mode = b.dataset.m; draw(); });
  const grid = document.getElementById("g"), tip = document.getElementById("tip");
  grid.querySelectorAll(".cell").forEach(el => {
    el.onmouseenter = () => {
      const r = +el.dataset.r, c = +el.dataset.c;
      grid.classList.add("hov");
      grid.querySelectorAll(".cell").forEach(o => { o.classList.toggle("line", +o.dataset.r===r); o.classList.toggle("hi", o===el); });
      const v = D.val[r][c], n = D.cnt[r][c], d = D.den[r][c];
      let h = `<b>${esc(D.rows[r])}</b><br><span class="s">${esc((D.catLabel?D.catLabel+" ":"")+D.cols[c])}</span><br>`;
      h += `<b class="v">${fmt(M[r][c])}</b>`;
      if (mode==="pct" && n!==null && n!==undefined) h += `<br>${fmtN(n)}${d?" of "+fmtN(d):""} ${esc(D.unit)}`;
      else if (mode==="count" && D.isPct && v!==null && v!==undefined) h += `<br>${v.toFixed(1)}% of ${esc(D.unit)}`;
      tip.innerHTML = h; tip.style.display = "block";
      // pin the box next to the cell (right of it, or left if there's no room), kept inside the chart
      const box = root.getBoundingClientRect(), cr = el.getBoundingClientRect();
      let x = cr.right - box.left + 8, y = cr.top - box.top;
      if (x + tip.offsetWidth > box.width - 4) x = cr.left - box.left - tip.offsetWidth - 8;
      if (x < 4) x = 4;
      if (y + tip.offsetHeight > box.height - 4) y = Math.max(4, box.height - tip.offsetHeight - 4);
      tip.style.left = x + "px"; tip.style.top = y + "px";
    };
    el.onmouseleave = () => { grid.classList.remove("hov"); grid.querySelectorAll(".cell").forEach(o => o.classList.remove("hi","line")); tip.style.display = "none"; };
  });
}
draw();
(function(){function fit(){var r=document.getElementById("root");if(!r||!window.frameElement)return;
  var h=Math.ceil(r.getBoundingClientRect().height);if(h<50)return;
  window.frameElement.style.height=(h+8)+"px";window.frameElement.height=h+8;}
  window.addEventListener("load",fit);setTimeout(fit,200);setTimeout(fit,800);
  if(window.ResizeObserver){new ResizeObserver(fit).observe(document.body);}})();
</script></body></html>"""
