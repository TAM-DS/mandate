def test_region_rule_found_through_lineage(engine):
    rules = engine.sql.rules_for(["marisol-bay", "marisol", "region-gulf", "global"], "betting")
    assert [r["id"] for r in rules] == ["R-2"]


def test_cap_lookup(engine):
    assert engine.sql.cap("fizzle-cola", "E1") == {"max_impressions": 1_000_000, "booked": 950_000}
    assert engine.sql.cap("fizzle-cola", "E3") is None


def test_reviewed(engine):
    assert engine.sql.is_reviewed("norland") and not engine.sql.is_reviewed("corvane")
