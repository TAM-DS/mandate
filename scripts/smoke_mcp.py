"""Exercise the installed mandate-mcp executable over stdio in a disposable directory."""

import asyncio
import json
import shutil
import tempfile
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


async def check() -> None:
    command = shutil.which("mandate-mcp")
    assert command, "Activate the environment where Mandate was installed."
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "receipts.jsonl"
        server = StdioServerParameters(command=command, env={"MANDATE_LEDGER": str(path)}, cwd=tmp)
        async with stdio_client(server) as (read, write), ClientSession(read, write) as client:
            await client.initialize()
            tools = {tool.name: tool for tool in (await client.list_tools()).tools}
            assert set(tools) == {"clear_placement", "get_receipt", "verify_receipts"}
            assert tools["clear_placement"].input_schema["properties"]["impressions"]["minimum"] == 0

            async def call(name, **params):
                result = await client.call_tool(name, params)
                assert not result.is_error, result.content
                return result.structured_content or json.loads(result.content[0].text)

            spot = {"brand": "fizzle-cola", "slot": "E1-S1"}
            for value in (-100, True, 1.5, "10"):
                bad = await client.call_tool("clear_placement", {**spot, "impressions": value})
                assert bad.is_error, (value, bad)
            assert not path.exists()

            cases = [
                ("fizzle-cola", "E1-S1", 50_000, "CLEAR"),
                ("fizzle-cola", "E1-S1", 50_001, "BLOCK"),
                ("bloom-telecom", "E2-S2", 0, "REFUSE"),
                ("bloom-telecom", "E4-S3", 0, "BLOCK"),
            ]
            for brand, slot, volume, expected in cases:
                out = await call("clear_placement", brand=brand, slot=slot, impressions=volume)
                assert out["decision"] == expected, out
                receipt = await call("get_receipt", receipt_id=out["receipt_id"])
                assert receipt["decision"] == expected and receipt["request"] == out["request"]
                print(brand, slot, volume, expected)
            assert await call("verify_receipts") == {"ok": True, "entries": len(cases), "broken_at": None}

            lines = path.read_bytes().splitlines(keepends=True)
            path.write_bytes(b"".join(lines[:-1]))
            status = await call("verify_receipts")
            assert not status["ok"] and status["broken_at"] == len(cases), status
            blocked = await client.call_tool("clear_placement", spot)
            assert blocked.is_error and "No clearance issued" in blocked.content[0].text
            lookup = await client.call_tool("get_receipt", {"receipt_id": out["receipt_id"]})
            assert lookup.is_error and "verify_receipts" in lookup.content[0].text
            assert path.read_bytes() == b"".join(lines[:-1])
            print("All three MCP tools passed, including invalid inputs and a deleted final receipt.")


if __name__ == "__main__":
    asyncio.run(check())
