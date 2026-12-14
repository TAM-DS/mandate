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
