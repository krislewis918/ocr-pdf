from string import Formatter

from ocr_app.i18n import STRINGS, Translator


def _fields(template: str) -> set[str]:
    return {name for _, name, _, _ in Formatter().parse(template) if name is not None}


def test_language_catalogs_have_the_same_keys_and_placeholders() -> None:
    assert STRINGS["vi"].keys() == STRINGS["en"].keys()
    for key in STRINGS["vi"]:
        assert _fields(STRINGS["vi"][key]) == _fields(STRINGS["en"][key]), key


def test_translator_switches_language_at_runtime() -> None:
    translator = Translator("vi")
    assert translator("action.start") == "Bắt đầu OCR"
    translator.set_language("en")
    assert translator("action.start") == "Start OCR"
