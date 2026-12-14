import ast
import asyncio
from pathlib import Path

SRC = Path(__file__).resolve().parents[1] / "src" / "mandate"
NETWORK = {"requests", "httpx", "urllib", "socket", "aiohttp", "http"}


def _imports(path):
    tree = ast.parse(path.read_text())
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            yield from (a.name.split(".")[0] for a in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
            yield node.module.split(".")[0]


def test_no_network_libraries_in_src():
    for f in SRC.glob("*.py"):
        assert not set(_imports(f)) & NETWORK, f.name


def test_gate_never_sees_similarity_scores():
    # The decision is made from check statuses only; the vector store is not imported.
    assert "vector_path" not in (SRC / "gate.py").read_text()


def test_exactly_three_tools():
    from mandate import server

    tools = asyncio.run(server.mcp.list_tools())
    assert tuple(sorted(t.name for t in tools)) == tuple(sorted(server.TOOL_NAMES))
    ro = {t.name: t.annotations.read_only_hint for t in tools}
    assert ro["get_receipt"] and ro["verify_receipts"]
