"""노드 스키마 lookup: 존재하지 않는 노드/소켓을 쓰기 전에 확인한다."""
from __future__ import annotations
import json
from pathlib import Path

SCHEMA_PATH = Path(__file__).parent / "data" / "blender_node_schema.json"
_S = None

def load(p: Path = SCHEMA_PATH) -> dict:
    global _S
    if _S is None or p != SCHEMA_PATH:
        data = json.loads(Path(p).read_text(encoding="utf-8"))
        if p != SCHEMA_PATH:
            return data
        _S = data
    return _S

def has_node(tree: str, node: str) -> bool:
    return node in load()["trees"].get(tree, {})

def has_socket(tree: str, node: str, socket: str, direction: str = "inputs") -> bool:
    n = load()["trees"].get(tree, {}).get(node)
    return bool(n) and any(socket in (s["name"], s["id"]) for s in n[direction])

def sockets(tree: str, node: str, direction: str = "inputs"):
    n = load()["trees"].get(tree, {}).get(node)
    return None if n is None else [s["name"] for s in n[direction]]
