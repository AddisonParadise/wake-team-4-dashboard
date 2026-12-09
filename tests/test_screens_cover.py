"""The app opens on the cover: the database's name and the brief, word for word."""

import re
from html import unescape
from pathlib import Path

from dashboard import brand

ROOT = Path(__file__).resolve().parent.parent


def test_the_letter_is_the_brief_word_for_word():
    shown = unescape(re.sub(r"<[^>]+>", " ", brand.letter(brand.BRIEF.read_text(encoding="utf-8"))))
    brief = (ROOT / "briefs" / "stakeholder-email.md").read_text(encoding="utf-8")
    assert shown.split() == brief.split()


def test_the_app_opens_on_the_cover(engine):
    from streamlit.runtime.secrets import secrets_singleton
    from streamlit.testing.v1 import AppTest

    secrets_singleton._reset()
    at = AppTest.from_file(str(ROOT / "streamlit_app.py"), default_timeout=60).run()
    assert not at.exception
    page = " ".join(block.proto.body for block in at.get("html"))
    assert "streetfare" in page and "Dispatch Efficiency Meeting" in page
    at.button[0].click().run()  # on to the first screen
    assert not at.exception
    assert at.sidebar.radio[0].value == "When"
