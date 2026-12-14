def test_ancestors_walk_city_to_global(engine):
    assert engine.graph.ancestors("qadira-city") == [
        "qadira-city",
        "qadira",
        "region-gulf",
        "global",
    ]


def test_parent_of_brand(engine):
    assert engine.graph.parent_of("orbit-wallet") == "orbit-financial"


def test_grant_found_two_hops_up(engine):
    grants = engine.graph.grants_covering("E1", "soft_drinks")
    assert [(g["contract"], g["territory"]) for g in grants] == [("C-101", "region-gulf")]


def test_series_scope_excludes_other_events(engine):
    # Marisol is inside Region Gulf, but the Marisol Bay Classic is not a series match.
    assert engine.graph.grants_covering("E3", "soft_drinks") == []


def test_event_scope_excludes_other_events_in_same_country(engine):
    assert engine.graph.grants_covering("E8", "payments") == []  # Halden, Norland


def test_both_current_versions_returned(engine):
    grants = engine.graph.grants_covering("E5", "payments")
    assert {(g["contract"], g["version"]) for g in grants} == {("C-106", 1), ("C-106", 2)}
