"""Build an interactive HTML map of the Moroccan rap collaboration network.

Two rappers are linked when they appear on the same track (shared song_id).
Edge thickness = shared tracks; node size = number of collaborators; node color =
detected community ("scene"). Layout is precomputed with networkx and FROZEN
(physics off) so it loads instantly with no jitter.

Robustness choices that matter:
  * the vis-network library is INLINED (no CDN / relative-path dependency),
  * the graph data lives in an inert <script type="application/json"> block with
    every '<' escaped to \\u003c, so no artist name or song title can ever break
    HTML or JS parsing.

    python -m scraper.build_collab_map
"""
from __future__ import annotations

import argparse
import glob
import itertools
import json
import math
from collections import defaultdict

import networkx as nx

from . import config

OUT_DEFAULT = config.ROOT / "index.html"   # GitHub Pages serves index.html at the site root
LIB_PATH = config.ROOT / "assets" / "vis-network.min.js"
REPO_URL = "https://github.com/M3nnoun/rap-morocco"

PALETTE = [
    "#ff4d6d", "#4cc9f0", "#ffd166", "#06d6a0", "#f72585", "#7b2ff7",
    "#ff9e00", "#39ff14", "#00bbf9", "#fb5607", "#ff006e", "#8338ec",
    "#3a86ff", "#ffbe0b", "#fee440", "#e0aaff", "#80ffdb", "#ff7b00",
]
ISOLATED_COLOR = "#39404f"


def build_graph():
    artists, song_to_slugs = {}, defaultdict(set)
    for f in glob.glob(str(config.ARTISTS_DIR / "*.json")):
        a = json.loads(open(f, encoding="utf-8").read())
        artists[a["slug"]] = {"name": a["name"], "songs": a.get("song_count") or 0}
        for s in a.get("songs", []):
            sid = s.get("song_id")
            if sid is not None:
                song_to_slugs[sid].add(a["slug"])
    edge_w = defaultdict(int)
    for slugs in song_to_slugs.values():
        if len(slugs) > 1:
            for x, y in itertools.combinations(sorted(slugs), 2):
                edge_w[(x, y)] += 1
    return artists, edge_w


def layout_and_communities(artists, edge_w):
    G = nx.Graph()
    G.add_nodes_from(artists)
    for (a, b), w in edge_w.items():
        G.add_edge(a, b, weight=w)

    connected = [n for n in G.nodes if G.degree(n) > 0]
    H = G.subgraph(connected)

    comm_of = {}
    try:
        for i, c in enumerate(nx.community.greedy_modularity_communities(H, weight="weight")):
            for n in c:
                comm_of[n] = i
    except Exception:
        for n in connected:
            comm_of[n] = 0

    pos = nx.spring_layout(H, weight="weight", k=4.5 / math.sqrt(max(len(H), 1)),
                           iterations=300, seed=42)
    S = 2800
    coords = {n: (p[0] * S, p[1] * S) for n, p in pos.items()}

    isolated = sorted((n for n in G.nodes if G.degree(n) == 0),
                      key=lambda n: artists[n]["name"].lower())
    cols, gap, y0 = 26, (2 * S) / 25, S + 700
    for i, n in enumerate(isolated):
        coords[n] = (-S + (i % cols) * gap, y0 + (i // cols) * 120)
    return G, comm_of, coords, set(isolated)


def to_visdata(artists, G, comm_of, coords, isolated):
    degrees = dict(G.degree())
    deg_sorted = sorted((degrees[n] for n in G.nodes if n not in isolated), reverse=True)
    hub_threshold = deg_sorted[min(24, len(deg_sorted) - 1)] if deg_sorted else 0

    nodes = []
    for slug, info in artists.items():
        deg = degrees.get(slug, 0)
        is_iso = slug in isolated
        x, y = coords[slug]
        nodes.append({
            "id": slug, "name": info["name"],
            "label": info["name"] if (deg >= hub_threshold and not is_iso) else None,
            "value": deg, "songs": info["songs"], "collabs": deg,
            "x": round(x), "y": round(y),
            "base": ISOLATED_COLOR if is_iso else PALETTE[comm_of.get(slug, 0) % len(PALETTE)],
            "comm": -1 if is_iso else comm_of.get(slug, 0), "iso": is_iso,
            "title": f"{info['name']} · {deg} collaborators · {info['songs']} songs",
        })
    edges = []
    for a, b in G.edges():
        w = G[a][b]["weight"]
        edges.append({"from": a, "to": b, "value": w, "title": f"{w} shared track(s)"})
    return nodes, edges


HTML = r"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Moroccan Rap - Collaboration Map</title>
<style>
  :root{--bg:#070a12;--panel:rgba(15,19,30,.85);--line:#222a3a;--ink:#eef1f7;--mut:#8b95ab;--accent:#ff4d6d}
  *{box-sizing:border-box}
  html,body{margin:0;height:100%;background:var(--bg);color:var(--ink);
    font-family:"Trebuchet MS",Verdana,system-ui,sans-serif;overflow:hidden}
  #net{position:absolute;inset:0;opacity:0;transition:opacity .4s ease;
    background:radial-gradient(900px 600px at 18% 12%,rgba(247,37,133,.10),transparent 60%),
      radial-gradient(900px 700px at 85% 88%,rgba(76,201,240,.10),transparent 60%),var(--bg)}
  #net.ready{opacity:1}
  #loading{position:fixed;inset:0;display:flex;align-items:center;justify-content:center;
    color:#8b95ab;font-size:14px;z-index:4;letter-spacing:.5px}
  #loading.hide{display:none}
  .panel{position:fixed;background:var(--panel);backdrop-filter:blur(14px);
    border:1px solid var(--line);border-radius:16px;z-index:5;box-shadow:0 20px 50px rgba(0,0,0,.45)}
  #side{top:18px;left:18px;width:330px;padding:18px}
  #side h1{font-weight:800;font-size:20px;margin:0;letter-spacing:.3px;
    background:linear-gradient(90deg,#ff4d6d,#ffd166 55%,#4cc9f0);
    -webkit-background-clip:text;background-clip:text;color:transparent}
  #side .sub{font-size:12.5px;color:var(--mut);margin:6px 0 14px}
  #search{width:100%;padding:10px 12px;border-radius:10px;border:1px solid #2a3346;
    background:#0c1120;color:var(--ink);font-family:inherit;font-size:13.5px;outline:none}
  #search:focus{border-color:var(--accent);box-shadow:0 0 0 3px rgba(255,77,109,.18)}
  .row{display:flex;gap:8px;margin-top:10px;flex-wrap:wrap}
  .chip{flex:1;min-width:90px;text-align:center;padding:8px 6px;border-radius:10px;border:1px solid #2a3346;
    background:#0e1320;color:#cdd6e6;font-size:12px;cursor:pointer;transition:.15s;user-select:none}
  .chip:hover{background:#16203a;border-color:#3a4a6a}
  .chip.on{background:linear-gradient(180deg,#ff4d6d,#d23457);color:#fff;border-color:transparent}
  #info{margin-top:14px;font-size:12.5px;color:var(--mut);line-height:1.55;min-height:18px}
  #info b{color:var(--ink)}
  #legend{bottom:18px;left:18px;padding:12px 14px;max-width:330px;font-size:11.5px}
  #legend .lg-title{font-weight:700;font-size:11px;color:var(--mut);text-transform:uppercase;
    letter-spacing:1.5px;margin-bottom:8px}
  .sw{display:inline-flex;align-items:center;gap:6px;margin:3px 10px 3px 0;color:#c5cdde}
  .dot{width:11px;height:11px;border-radius:50%;display:inline-block;box-shadow:0 0 8px currentColor}
  #hint{right:18px;top:18px;padding:10px 14px;font-size:11.5px;color:var(--mut);max-width:230px}
  #hint b{color:#c5cdde}
  #gh{display:inline-block;margin-top:14px;padding:8px 12px;border-radius:9px;text-decoration:none;
    font-size:12.5px;color:#fff;background:linear-gradient(135deg,#1f2733,#2b3647);
    border:1px solid #3a4658;transition:.15s}
  #gh:hover{background:linear-gradient(135deg,#2b3647,#3a4658);border-color:#536173}
</style>
</head>
<body>
<div id="net"></div>
<div id="loading">spacing out the network…</div>
<div id="side" class="panel">
  <h1>Moroccan Rap &middot; Collab Map</h1>
  <div class="sub">__NODE_COUNT__ rappers &middot; __EDGE_COUNT__ collaborations &middot; __COMM_COUNT__ scenes</div>
  <input id="search" list="names" placeholder="Search a rapper..." autocomplete="off">
  <datalist id="names"></datalist>
  <div class="row">
    <div class="chip" id="t-labels">Labels: hubs</div>
    <div class="chip on" id="t-iso">Solo artists</div>
    <div class="chip" id="t-reset">Reset</div>
  </div>
  <div id="info">Click a rapper to spotlight their collaborators.</div>
  <a id="gh" href="__REPO_URL__" target="_blank" rel="noopener">&#9733; View project on GitHub</a>
</div>
<div id="legend" class="panel"><div class="lg-title">Scenes (communities)</div><div id="legend-body"></div></div>
<div id="hint" class="panel"><b>Drag</b> to pan &middot; <b>scroll</b> to zoom &middot; <b>click</b> a node to focus.</div>

<script>__VISLIB__</script>
<script type="application/json" id="graph-data">__DATA__</script>
<script>
const D=JSON.parse(document.getElementById('graph-data').textContent);
const NODES=D.nodes, EDGES=D.edges, COMM_COLORS=D.commColors;
const CORE_IDS=NODES.filter(n=>!n.iso).map(n=>n.id);
const baseEdge='rgba(120,140,180,.16)';
const nodes=new vis.DataSet(NODES.map(n=>({
  id:n.id,label:n.label||undefined,x:n.x,y:n.y,value:n.value,title:n.title,
  fixed:n.iso?{x:true,y:true}:false,   // pin solo artists; let the core spread
  color:{background:n.base,border:n.base,highlight:{background:'#fff',border:n.base}},
  shadow:{enabled:!n.iso,color:n.base,size:14,x:0,y:0},
  font:{color:'#f3f6fc',size:14,strokeWidth:3,strokeColor:'#05070d'}
})));
const edges=new vis.DataSet(EDGES.map((e,i)=>({id:i,from:e.from,to:e.to,value:e.value,title:e.title,
  color:{color:baseEdge,highlight:'#ffd166'}})));
const net=new vis.Network(document.getElementById('net'),{nodes,edges},{
  nodes:{shape:'dot',scaling:{min:8,max:52,label:{enabled:false}},borderWidth:2},
  edges:{smooth:{type:'continuous',roundness:.2},scaling:{min:.3,max:6},selectionWidth:2.5},
  interaction:{hover:true,tooltipDelay:120,hideEdgesOnDrag:true,multiselect:false},
  physics:{enabled:true,
    barnesHut:{gravitationalConstant:-30000,centralGravity:0.12,springLength:160,
               springConstant:0.015,damping:0.5,avoidOverlap:1},
    stabilization:{enabled:true,iterations:700,updateInterval:40,fit:false},
    minVelocity:0.6}
});
// Stabilize (spaced, no overlap) then FREEZE so there's no ongoing motion.
net.once('stabilizationIterationsDone',()=>{
  net.setOptions({physics:false});
  net.fit({nodes:CORE_IDS,animation:false});
  document.getElementById('net').classList.add('ready');
  document.getElementById('loading').classList.add('hide');
});

const dl=document.getElementById('names');
NODES.slice().sort((a,b)=>a.name.localeCompare(b.name)).forEach(n=>{
  const o=document.createElement('option');o.value=n.name;dl.appendChild(o);});

const sizes={};NODES.forEach(n=>{if(!n.iso)sizes[n.comm]=(sizes[n.comm]||0)+1;});
document.getElementById('legend-body').innerHTML=
  Object.entries(sizes).sort((a,b)=>b[1]-a[1]).slice(0,8).map(([c,s])=>
   `<span class="sw"><span class="dot" style="color:${COMM_COLORS[c]};background:${COMM_COLORS[c]}"></span>${s} artists</span>`).join('');

let showAllLabels=false, showIso=true;
function applyLabels(){nodes.update(NODES.map(n=>({id:n.id,
  label:showAllLabels?((showIso||!n.iso)?n.name:undefined):(n.label||undefined)})));}
function applyIso(){nodes.update(NODES.filter(n=>n.iso).map(n=>({id:n.id,hidden:!showIso})));}
function resetView(){
  nodes.update(NODES.map(n=>({id:n.id,
    color:{background:n.base,border:n.base,highlight:{background:'#fff',border:n.base}},
    font:{color:'#f3f6fc',size:14,strokeWidth:3,strokeColor:'#05070d'},opacity:1})));
  edges.update(EDGES.map((e,i)=>({id:i,color:{color:baseEdge,highlight:'#ffd166'}})));
  applyLabels();document.getElementById('info').innerText='Click a rapper to spotlight their collaborators.';
}
function focusNode(id){
  const nb=new Set([id,...net.getConnectedNodes(id)]);
  nodes.update(NODES.map(n=>{const k=nb.has(n.id);return{id:n.id,
    color:k?{background:n.base,border:'#fff'}:{background:'#1a2030',border:'#1a2030'},
    opacity:k?1:.18,label:k?n.name:undefined,
    font:{color:k?'#fff':'rgba(160,170,190,.25)',size:k?15:13,strokeWidth:3,strokeColor:'#05070d'}};}));
  const conn=net.getConnectedEdges(id);
  edges.update(EDGES.map((e,i)=>({id:i,color:{color:conn.includes(i)?'#ffd166':'rgba(90,100,130,.05)'}})));
  const me=NODES.find(n=>n.id===id);
  document.getElementById('info').innerHTML=`<b>${me.name}</b><br>${me.collabs} collaborators &middot; ${me.songs} songs`;
}
net.on('click',p=>{p.nodes.length?focusNode(p.nodes[0]):resetView();});
net.on('hoverNode',p=>{const n=nodes.get(p.node);if(!n.label)nodes.update({id:p.node,label:NODES.find(x=>x.id===p.node).name});});
net.on('blurNode',p=>{const base=NODES.find(x=>x.id===p.node);
  if(!showAllLabels&&!base.label&&!net.getSelectedNodes().includes(p.node))nodes.update({id:p.node,label:undefined});});
document.getElementById('t-labels').onclick=function(){showAllLabels=!showAllLabels;
  this.classList.toggle('on',showAllLabels);this.innerText='Labels: '+(showAllLabels?'all':'hubs');applyLabels();};
document.getElementById('t-iso').onclick=function(){showIso=!showIso;
  this.classList.toggle('on',showIso);applyIso();applyLabels();};
document.getElementById('t-reset').onclick=()=>{resetView();net.fit({nodes:showIso?undefined:CORE_IDS,animation:true});};
document.getElementById('search').addEventListener('change',e=>{
  const hit=NODES.find(n=>n.name.toLowerCase()===e.target.value.toLowerCase());
  if(hit){net.selectNodes([hit.id]);focusNode(hit.id);net.focus(hit.id,{scale:1.1,animation:{duration:600}});}});
</script>
</body>
</html>
"""


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(OUT_DEFAULT))
    args = ap.parse_args()

    artists, edge_w = build_graph()
    G, comm_of, coords, isolated = layout_and_communities(artists, edge_w)
    nodes, edges = to_visdata(artists, G, comm_of, coords, isolated)
    n_comm = len(set(comm_of.values()))
    comm_colors = {str(i): PALETTE[i % len(PALETTE)] for i in range(n_comm)}

    # Inert data block: escape every '<' so no name/title can break parsing.
    data_json = json.dumps({"nodes": nodes, "edges": edges, "commColors": comm_colors},
                           ensure_ascii=False).replace("<", "\\u003c")
    vislib = LIB_PATH.read_text(encoding="utf-8").replace("</script", "<\\/script")

    html = (HTML
            .replace("__VISLIB__", vislib)
            .replace("__DATA__", data_json)
            .replace("__REPO_URL__", REPO_URL)
            .replace("__NODE_COUNT__", str(len(nodes)))
            .replace("__EDGE_COUNT__", str(len(edges)))
            .replace("__COMM_COUNT__", str(n_comm)))
    open(args.out, "w", encoding="utf-8").write(html)
    print(f"Wrote {args.out}")
    print(f"nodes: {len(nodes)} | edges: {len(edges)} | communities: {n_comm} | isolated: {len(isolated)}")


if __name__ == "__main__":
    main()
