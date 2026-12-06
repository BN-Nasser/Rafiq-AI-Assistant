"""Turn the memory layers into a small graph (nodes + edges) for the Control Center.

Pure functions, no database imports, so it can be tested offline. The route in
api/routes/memory_graph.py reads the real Chroma collections and calls build_graph.
Read only: nothing here writes or deletes memory.
"""
import re
from typing import Any, Dict, List
from utils.parsing import safe_int

LAYER_LABELS = {
    "semantic": "Facts",
    "episodic": "Events",
    "preferences": "Preferences",
    "working": "Working",
}

_STOP = set("the a an and or of to in on for with is are was were be it this that you your i my me we our at as by from "
            "not but have has had do does did will would can could should about into over than then so if user "
            "من في على إلى عن مع هو هي أنا انا ده دي ال".split())


def _words(text: str) -> List[str]:
    out = []
    for w in re.findall(r"[\w\u0600-\u06FF]{4,}", (text or "").lower()):
        if w not in _STOP and not w.isdigit():
            out.append(w)
    return out


def _clip(text: str, n: int) -> str:
    text = " ".join((text or "").split())
    return text if len(text) <= n else text[: n - 1].rstrip() + "…"


def build_graph(layers: Dict[str, Dict[str, Any]], max_per_layer: int = 24, links_per_node: int = 2) -> Dict[str, Any]:
    """layers: {key: {"count": int, "items": [{"id", "text", "meta"}]}}"""
    nodes: List[dict] = [{"id": "you", "kind": "root", "label": "You", "layer": None}]
    edges: List[dict] = []
    counts: Dict[str, int] = {}
    keywords: Dict[str, set] = {}
    for key in sorted(layers):
        layer = layers[key] or {}
        items = list(layer.get("items") or [])[:max_per_layer]
        total = safe_int(layer.get("count", len(items)) or 0)
        counts[key] = total
        hub = f"layer:{key}"
        nodes.append({"id": hub, "kind": "hub", "layer": key, "label": LAYER_LABELS.get(key, key.title()),
                      "count": total})
        edges.append({"from": "you", "to": hub, "kind": "layer"})
        for i, it in enumerate(items):
            nid = f"{key}:{it.get('id') or i}"
            text = str(it.get("text") or "")
            meta = it.get("meta") or {}
            node = {"id": nid, "kind": "item", "layer": key, "label": _clip(text, 48), "text": _clip(text, 280)}
            imp = meta.get("importance")
            if isinstance(imp, (int, float)):
                node["importance"] = imp
            nodes.append(node)
            edges.append({"from": hub, "to": nid, "kind": "has"})
            keywords[nid] = set(_words(text))
    # link items that share at least 2 meaningful words (strongest first, capped per node)
    ids = sorted(keywords)
    cand = []
    for a in range(len(ids)):
        for b in range(a + 1, len(ids)):
            shared = keywords[ids[a]] & keywords[ids[b]]
            if len(shared) >= 2:
                cand.append((len(shared), ids[a], ids[b], sorted(shared)[:3]))
    cand.sort(key=lambda c: (-c[0], c[1], c[2]))
    used: Dict[str, int] = {}
    for n, a, b, shared in cand:
        if used.get(a, 0) >= links_per_node or used.get(b, 0) >= links_per_node:
            continue
        used[a] = used.get(a, 0) + 1
        used[b] = used.get(b, 0) + 1
        edges.append({"from": a, "to": b, "kind": "related", "shared": shared})
    shown = sum(1 for n in nodes if n["kind"] == "item")
    return {"nodes": nodes, "edges": edges,
            "counts": counts, "total": sum(counts.values()), "shown": shown,
            "truncated": shown < sum(counts.values())}
