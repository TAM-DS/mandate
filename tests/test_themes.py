from mandate.themes import clause_themes, transcript_signals


def test_graphic_injury_is_not_also_plain_injury():
    assert clause_themes("violence, graphic injury or gambling") == {
        "violence",
        "graphic_injury",
        "gambling",
    }


def test_signals_name_the_words_matched():
    assert transcript_signals("A red-card brawl; punches are thrown")["violence"] == [
        "brawl",
        "punch",
    ]


def test_scuffles_and_shoves_are_matched_as_words():
    assert transcript_signals("Scuffles. A fan was shoved.")["violence"] == ["scuffles", "shoved"]
    assert transcript_signals("Shoving and scuffling")["violence"] == ["shoving", "scuffling"]
    assert "violence" not in transcript_signals("The crew shovels snow and shuffles the cones.")
