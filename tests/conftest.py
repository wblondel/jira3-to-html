import os
from collections import defaultdict

import pytest


def make_xml(*elements):
    """Wrap elements in the Jira XML root element."""
    body = "\n".join(elements)
    return f'<?xml version="1.0" encoding="UTF-8"?>\n<entity-engine-xml>\n{body}\n</entity-engine-xml>'


@pytest.fixture
def write_xml(tmp_path):
    """Write XML content to a temp file and return its path."""
    def _write(content):
        p = tmp_path / "export.xml"
        p.write_text(content, encoding="utf-8")
        return str(p)
    return _write


@pytest.fixture
def minimal_lookups():
    return {
        "projects":            {"10": {"key": "TEST", "name": "Test Project", "lead": "jdoe", "description": ""}},
        "issue_types":         {"1": "Bug", "2": "Story"},
        "statuses":            {"1": "Open", "2": "Closed"},
        "priorities":          {"1": "Major", "2": "Minor"},
        "resolutions":         {"1": "Fixed"},
        "custom_fields":       {"1": "My Field"},
        "custom_field_options":{},
        "link_types":          {"1": {"name": "Duplicate", "outward": "duplicates", "inward": "is duplicated by"}},
        "versions":            {"1": {"name": "1.0", "project_id": "10"}},
        "components":          {"1": {"name": "Backend", "project_id": "10"}},
        "users":               {"jdoe": "John Doe"},
        "security_levels":     {},
    }


@pytest.fixture
def minimal_parsed_data(minimal_lookups):
    issues = {
        "100": {
            "id": "100", "key": "TEST-1", "project_id": "10",
            "type": "Bug", "status": "Open", "priority": "Major",
            "resolution": "Unresolved", "security": "None",
            "summary": "First issue", "description": "A description",
            "environment": "", "duedate": "", "reporter": "John Doe",
            "assignee": "John Doe", "created": "2024-01-01 10:00:00",
            "updated": "2024-01-02 10:00:00", "timeoriginalestimate": "0m",
            "timeestimate": "0m", "timespent": "0m",
        },
    }
    return (
        minimal_lookups,
        issues,
        defaultdict(list),   # comments
        defaultdict(list),   # attachments
        defaultdict(list),   # custom_values
        defaultdict(list),   # worklogs
        defaultdict(list),   # history_items
        defaultdict(list),   # issue_links
        defaultdict(list),   # subtasks
        defaultdict(list),   # fix_versions
        defaultdict(list),   # issue_components
        defaultdict(list),   # voters
        defaultdict(list),   # watchers
    )


@pytest.fixture
def patched_renderer(tmp_path, monkeypatch):
    """Redirect all renderer output paths to tmp_path."""
    browse = str(tmp_path / "browse")
    secure = str(tmp_path / "secure")
    attach = str(tmp_path / "attach")

    os.makedirs(browse, exist_ok=True)
    os.makedirs(secure, exist_ok=True)
    os.makedirs(attach, exist_ok=True)

    monkeypatch.setattr("jira_parser.renderer.BROWSE_DIR", browse)
    monkeypatch.setattr("jira_parser.renderer.SECURE_DIR", secure)
    monkeypatch.setattr("jira_parser.renderer.ATTACH_DIR", attach)
    monkeypatch.setattr("jira_parser.renderer.OUTPUT_DIR", str(tmp_path))
    monkeypatch.setattr("jira_parser.renderer.ATTACHMENTS_RAW_DIR", str(tmp_path / "raw_attachments"))

    return tmp_path
