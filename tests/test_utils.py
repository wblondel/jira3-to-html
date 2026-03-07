import os

import pytest

from jira_parser.utils import format_time, setup_directories


class TestFormatTime:
    def test_none_returns_zero(self):
        assert format_time(None) == "0m"

    def test_zero_string_returns_zero(self):
        assert format_time("0") == "0m"

    def test_empty_string_returns_zero(self):
        assert format_time("") == "0m"

    def test_minutes_only(self):
        assert format_time("60") == "1m"

    def test_multiple_minutes(self):
        assert format_time("300") == "5m"

    def test_sub_minute_seconds_rounds_to_zero(self):
        assert format_time("30") == "0m"

    def test_hours_only(self):
        assert format_time("3600") == "1h"

    def test_multiple_hours(self):
        assert format_time("7200") == "2h"

    def test_hours_and_minutes(self):
        assert format_time("3660") == "1h 1m"

    def test_hours_and_multiple_minutes(self):
        assert format_time("5400") == "1h 30m"

    def test_large_value(self):
        assert format_time("36000") == "10h"

    def test_invalid_string_returned_as_is(self):
        assert format_time("not-a-number") == "not-a-number"

    def test_float_string_returned_as_is(self):
        assert format_time("3600.5") == "3600.5"


class TestSetupDirectories:
    def test_creates_browse_dir(self, tmp_path, monkeypatch):
        browse = str(tmp_path / "browse")
        monkeypatch.setattr("jira_parser.utils.BROWSE_DIR", browse)
        monkeypatch.setattr("jira_parser.utils.ATTACH_DIR", str(tmp_path / "attach"))
        setup_directories()
        assert os.path.isdir(browse)

    def test_creates_attach_dir(self, tmp_path, monkeypatch):
        attach = str(tmp_path / "attach")
        monkeypatch.setattr("jira_parser.utils.BROWSE_DIR", str(tmp_path / "browse"))
        monkeypatch.setattr("jira_parser.utils.ATTACH_DIR", attach)
        setup_directories()
        assert os.path.isdir(attach)

    def test_idempotent(self, tmp_path, monkeypatch):
        browse = str(tmp_path / "browse")
        attach = str(tmp_path / "attach")
        monkeypatch.setattr("jira_parser.utils.BROWSE_DIR", browse)
        monkeypatch.setattr("jira_parser.utils.ATTACH_DIR", attach)
        setup_directories()
        setup_directories()  # must not raise
        assert os.path.isdir(browse)
