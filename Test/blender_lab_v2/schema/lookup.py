import json; from pathlib import Path
_S = None
def load(p=Path(__file__).parent / "blender_node_schema.json"):
    global _S
    if _S is None: _S = json.loads(Path(p).read_text(encoding="utf-8"))
    return _S
def has_socket(tree, node, socket, direction="inputs"):
    n = load()["trees"][tree].get(node)
    return bool(n) and any(socket in (s["name"], s["id"]) for s in n[direction])
def sockets(tree, node, direction="inputs"):
    n = load()["trees"][tree].get(node); return None if n is None else [s["name"] for s in n[direction]]
