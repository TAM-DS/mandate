import pytest


def test_conflicting_contract_versions_refuse(engine):
    r = engine.clear("lumencard", "E5-S1", record=False)
    assert r["decision"] == "REFUSE"
    assert "C-106" in r["reasons"][0] and r["next_step"]


def test_missing_transcript_matters_only_with_a_clause(engine):
    assert engine.clear("bloom-telecom", "E2-S2", record=False)["decision"] == "REFUSE"
    assert engine.clear("tidewater-air", "E2-S2", record=False)["decision"] == "CLEAR"


def test_unreviewed_jurisdiction_refuses(engine):
    r = engine.clear("tidewater-air", "E7-S1", record=False)
    assert r["decision"] == "REFUSE" and "Corvane" in r["reasons"][0]


def test_unknown_ids_refuse_and_list_valid_ids(engine):
    r = engine.clear("no-such-brand", "E1-S1", record=False)
    assert r["decision"] == "REFUSE" and "fizzle-cola" in r["reasons"][0]


def test_every_decision_reports_route_and_zero_spend(engine):
    r = engine.clear("nova-motors", "E6-S2", record=False)
    assert [s["question"] for s in r["route"]] == [
        "jurisdiction",
        "regulatory",
        "exclusivity",
        "cap",
        "brand_safety",
    ]
    assert r["telemetry"]["api_spend_usd"] == 0.0 and r["telemetry"]["model_tokens"] == 0


def test_brand_safety_clause_found_by_vector_search(engine):
    clause = engine.vector.safety_clause("bloom-group")
    assert clause is not None and clause[0].contract == "C-104"
    assert engine.vector.safety_clause("orbit-financial") is None


@pytest.mark.parametrize("value", [-100, -1, True, False, 1.5, 1.0, "10", None])
def test_invalid_volumes_never_produce_decisions_or_receipts(engine, value):
    before = engine.ledger.verify()
    with pytest.raises(ValueError, match="non-negative integer"):
        engine.clear("fizzle-cola", "E1-S1", value)
    assert engine.ledger.verify() == before


@pytest.mark.parametrize("volume, expected", [(0, "CLEAR"), (50_000, "CLEAR"), (50_001, "BLOCK")])
def test_exact_impression_boundary(engine, volume, expected):
    out = engine.clear("fizzle-cola", "E1-S1", volume, record=False)
    assert out["decision"] == expected
    assert engine.sql.cap("fizzle-cola", "E1")["booked"] == 950_000


def test_blank_transcript_cannot_clear_a_restricted_spot(engine, monkeypatch):
    monkeypatch.setattr(engine.vector, "transcript", lambda _: "  \n")
    out = engine.clear("bloom-telecom", "E4-S2", record=False)
    assert out["decision"] == "REFUSE"
    assert "missing" in out["reasons"][0]
