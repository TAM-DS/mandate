"""Mandate as an MCP server: local, read-only over the data, $0.

The host agent (Claude, or any MCP client) turns a person's question into a structured
request. Mandate answers it deterministically and writes a receipt. The model proposes;
the system decides what is authorized.
"""

from __future__ import annotations

from functools import lru_cache
from threading import Lock
from typing import Annotated, Any

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import ToolAnnotations
from pydantic import Field

from .engine import Mandate
from .ledger import Ledger, LedgerIntegrityError

# MCP dispatches synchronous tools to worker threads. The engine shares its DB connections.
_CLEAR_LOCK = Lock()
TOOL_NAMES = ("clear_placement", "get_receipt", "verify_receipts")

mcp = MCPServer(
    "mandate",
    instructions=(
        "Mandate clears ad placements during live broadcasts against contracts, regional "
        "rules, impression caps and brand-safety clauses. Call clear_placement with a brand "
        "id and a slot id. CLEAR means it may run. BLOCK means it must not, with the reason. "
        "REFUSE means evidence is missing or conflicting: do not run the spot, and pass the "
        "receipt to a person. Never present a REFUSE as a CLEAR."
    ),
)


@lru_cache(maxsize=1)
def _engine() -> Mandate:
    return Mandate()


@mcp.tool(
    description=(
        "Decide whether a brand's ad may run in a broadcast slot. Returns CLEAR, BLOCK or "
        "REFUSE, the reasons, each check with its evidence, and telemetry. Writes a receipt "
        "(metadata only) to the local ledger. Supply a non-negative integer for impressions. "
        "The check uses the booked snapshot and never reserves inventory."
    ),
    annotations=ToolAnnotations(read_only_hint=False, open_world_hint=False),
)
def clear_placement(
    brand: str, slot: str, impressions: Annotated[int, Field(strict=True, ge=0)] = 0
) -> dict[str, Any]:
    with _CLEAR_LOCK:
        try:
            return _engine().clear(brand, slot, impressions)
        except LedgerIntegrityError as exc:
            raise ToolError(f"{exc} No clearance issued. Run verify_receipts and review the ledger.") from exc
        except OSError as exc:
            raise ToolError(
                "No clearance issued. Check storage and run verify_receipts before retrying."
            ) from exc


@mcp.tool(
    description="Look up an earlier decision's receipt by receipt_id. Writes nothing.",
    annotations=ToolAnnotations(read_only_hint=True, open_world_hint=False),
)
def get_receipt(receipt_id: str) -> dict[str, Any]:
    try:
        return Ledger().get(receipt_id) or {"error": f"No receipt {receipt_id}."}
    except LedgerIntegrityError as exc:
        raise ToolError(f"{exc} Run verify_receipts and review the ledger.") from exc


@mcp.tool(
    description="Verify the receipt chain and its saved count and final hash. Writes nothing.",
    annotations=ToolAnnotations(read_only_hint=True, open_world_hint=False),
)
def verify_receipts() -> dict[str, Any]:
    return Ledger().verify()


def main() -> None:
    mcp.run("stdio")


if __name__ == "__main__":
    main()
