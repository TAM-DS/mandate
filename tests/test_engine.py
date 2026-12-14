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
