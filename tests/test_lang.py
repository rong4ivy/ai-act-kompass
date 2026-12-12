from kompass.lang import detect_lang


def test_german():
    assert detect_lang("Wann gilt die Transparenzpflicht?") == "de"


def test_english():
    assert detect_lang("When does the transparency duty apply?") == "en"


def test_tie_defaults_to_german():
    assert detect_lang("KI-VO 2024/1689") == "de"
