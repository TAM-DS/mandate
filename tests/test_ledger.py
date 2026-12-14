import json

from mandate.engine import Mandate


def test_chain_verifies_and_detects_tampering(world, ledger):
    m = Mandate(world, ledger=ledger)
    m.clear("summit-cola", "E1-S1")
    m.clear("bloom-telecom", "E4-S2")
    assert ledger.verify() == {"ok": True, "entries": 2, "broken_at": None}
    lines = ledger.path.read_text().splitlines()
    entry = json.loads(lines[0])
    entry["decision"] = "CLEAR"
    lines[0] = json.dumps(entry, sort_keys=True)
    ledger.path.write_text("\n".join(lines) + "\n")
    assert ledger.verify()["ok"] is False


def test_receipts_hold_ids_never_text(world, ledger):
    m = Mandate(world, ledger=ledger)
    m.clear("bloom-telecom", "E4-S2")
    raw = ledger.path.read_text()
    assert "brawl" not in raw and "punches" not in raw  # transcript text
    assert "must not be placed" not in raw  # contract text
    assert "segment:E4-G2" in raw and "clause:C-104" in raw  # references only


def test_get_receipt(world, ledger):
    m = Mandate(world, ledger=ledger)
    r = m.clear("nova-motors", "E6-S2")
    assert ledger.get(r["receipt_id"])["decision"] == "CLEAR"
