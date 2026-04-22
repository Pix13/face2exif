from datetime import datetime

import pytest

from reexif import parse_french_date


@pytest.mark.parametrize("text, expected", [
    ("sep 13, 2014 6:00:00 pm", datetime(2014, 9, 13, 18, 0, 0)),
    ("sept 13, 2014 6:00:00 pm", datetime(2014, 9, 13, 18, 0, 0)),
    ("jan 16, 2010 6:16:51 pm", datetime(2010, 1, 16, 18, 16, 51)),
    ("janv 16, 2010 6:16:51 pm", datetime(2010, 1, 16, 18, 16, 51)),
    ("avr 17, 2010 2:12:23 pm", datetime(2010, 4, 17, 14, 12, 23)),
    ("juil 30, 2009 2:12:28 pm", datetime(2009, 7, 30, 14, 12, 28)),
    ("déc 02, 2017 7:15:36 pm", datetime(2017, 12, 2, 19, 15, 36)),
    ("févr 05, 2020 12:00:00 am", datetime(2020, 2, 5, 0, 0, 0)),
    ("juin 01, 2021 12:00:00 pm", datetime(2021, 6, 1, 12, 0, 0)),
    ("août 15, 2022 11:59:59 am", datetime(2022, 8, 15, 11, 59, 59)),
    ("  sep 13, 2014 6:00:00 pm  ", datetime(2014, 9, 13, 18, 0, 0)),
])
def test_parses_known_formats(text, expected):
    assert parse_french_date(text) == expected


@pytest.mark.parametrize("text", ["", "not a date", "xyz 01, 2020 1:00:00 am", "sep 13, 2014"])
def test_returns_none_on_unparseable(text):
    assert parse_french_date(text) is None
