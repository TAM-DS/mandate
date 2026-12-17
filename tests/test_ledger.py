import json

import pytest

from mandate.engine import Mandate
from mandate.ledger import Ledger, LedgerIntegrityError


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


def test_unused_ledger_read_is_side_effect_free(tmp_path):
    ledger = Ledger(tmp_path / "new" / "log.jsonl")
    assert ledger.verify() == {"ok": True, "entries": 0, "broken_at": None}
    assert ledger.get("missing") is None
    assert not ledger.path.parent.exists()


@pytest.mark.parametrize("keep", [0, 1, 2])
def test_truncation_survives_restart_and_stops_reads_and_writes(ledger, keep):
    for number in range(3):
        ledger.append({"receipt_id": str(number)})
    remaining = b"".join(ledger.path.read_bytes().splitlines(keepends=True)[:keep])
    ledger.path.write_bytes(remaining)
    reopened = Ledger(ledger.path)
    result = reopened.verify()
    assert result["ok"] is False
    assert result["entries"] == keep
    assert result["broken_at"] == keep + 1
    with pytest.raises(LedgerIntegrityError):
        reopened.get("0")
    with pytest.raises(LedgerIntegrityError):
        reopened.append({"receipt_id": "new"})
    assert ledger.path.read_bytes() == remaining


def test_deleted_file_is_not_a_new_ledger(ledger):
    ledger.append({"receipt_id": "a"})
    ledger.path.unlink()
    assert not ledger.verify()["ok"]
    assert not ledger.path.exists()


@pytest.mark.parametrize("payload", [b"{", b"null\n", b"[]\n", b"\xff\n", b"\n"])
def test_corrupt_line_returns_diagnostic(ledger, payload):
    ledger.append({"receipt_id": "a"})
    ledger.path.write_bytes(ledger.path.read_bytes() + payload)
    result = ledger.verify()
    assert not result["ok"] and result["broken_at"] == 2


def test_other_valid_chain_of_equal_length_is_detected(ledger, tmp_path):
    ledger.append({"receipt_id": "a"})
    other = Ledger(tmp_path / "other.jsonl")
    other.append({"receipt_id": "b"})
    ledger.path.write_bytes(other.path.read_bytes())
    assert not ledger.verify()["ok"]


@pytest.mark.parametrize("payload", ["{", "null", '{"count":true}', '{"count":1}'])
def test_bad_checkpoint_is_not_replaced(ledger, payload):
    ledger.append({"receipt_id": "a"})
    ledger.checkpoint.write_text(payload)
    assert not ledger.verify()["ok"]
    with pytest.raises(LedgerIntegrityError):
        ledger.append({"receipt_id": "b"})
    assert ledger.checkpoint.read_text() == payload


def test_unanchored_legacy_ledger_requires_independent_evidence(ledger):
    first = ledger.append({"receipt_id": "a"})
    last = ledger.append({"receipt_id": "b"})
    ledger.checkpoint.unlink()
    original = ledger.path.read_bytes()
    assert not ledger.verify()["ok"]
    with pytest.raises(LedgerIntegrityError):
        ledger.append({"receipt_id": "c"})
    with pytest.raises(LedgerIntegrityError):
        ledger.restore_checkpoint(1, last["hash"])
    with pytest.raises(LedgerIntegrityError):
        ledger.restore_checkpoint(2, first["hash"])
    assert not ledger.checkpoint.exists()
    ledger.restore_checkpoint(2, last["hash"])
    assert ledger.path.read_bytes() == original
    assert ledger.verify()["ok"]
    with pytest.raises(FileExistsError):
        ledger.restore_checkpoint(2, last["hash"])
    assert ledger.append({"receipt_id": "c"})["seq"] == 3


def test_interrupted_checkpoint_update_fails_closed(ledger, monkeypatch):
    ledger.append({"receipt_id": "a"})
    before = ledger.checkpoint.read_bytes()

    def crash(entry):
        raise OSError("disk full")

    monkeypatch.setattr(ledger, "_save_checkpoint", crash)
    with pytest.raises(OSError, match="disk full"):
        ledger.append({"receipt_id": "b"})
    assert ledger.checkpoint.read_bytes() == before
    assert not Ledger(ledger.path).verify()["ok"]
