import os
from collections import defaultdict

import pytest

from jira_parser.renderer import _write_master_index, generate_html, generate_master_index
from tests.conftest import make_xml


# ---------------------------------------------------------------------------
# Master index
# ---------------------------------------------------------------------------

class TestWriteMasterIndex:
    def test_creates_index_file(self, patched_renderer):
        _write_master_index([
            {"key": "AAA", "name": "Alpha Project"},
            {"key": "BBB", "name": "Beta Project"},
        ])
        index = patched_renderer / "jira" / "index.html"
        assert index.exists()

    def test_projects_listed(self, patched_renderer):
        _write_master_index([
            {"key": "AAA", "name": "Alpha Project"},
            {"key": "BBB", "name": "Beta Project"},
        ])
        content = (patched_renderer / "jira" / "index.html").read_text()
        assert "Alpha Project" in content
        assert "AAA" in content
        assert "Beta Project" in content

    def test_projects_sorted_alphabetically(self, patched_renderer):
        _write_master_index([
            {"key": "ZZZ", "name": "Zebra"},
            {"key": "AAA", "name": "Antelope"},
        ])
        content = (patched_renderer / "jira" / "index.html").read_text()
        assert content.index("Antelope") < content.index("Zebra")

    def test_projects_without_key_excluded(self, patched_renderer):
        _write_master_index([
            {"key": None, "name": "Ghost Project"},
            {"key": "REAL", "name": "Real Project"},
        ])
        content = (patched_renderer / "jira" / "index.html").read_text()
        assert "Ghost Project" not in content
        assert "Real Project" in content

    def test_hub_links_generated(self, patched_renderer):
        _write_master_index([{"key": "TEST", "name": "Test Project"}])
        content = (patched_renderer / "jira" / "index.html").read_text()
        assert "/jira/browse/TEST/index.html" in content

    def test_none_project_name_shows_unknown(self, patched_renderer):
        """None name must not render as the string 'None'."""
        _write_master_index([{"key": "TEST", "name": None}])
        content = (patched_renderer / "jira" / "index.html").read_text()
        assert ">None<" not in content
        assert "Unknown Project" in content

    def test_project_name_html_escaped(self, patched_renderer):
        """Project names with HTML special chars must be escaped."""
        _write_master_index([{"key": "TEST", "name": "<Corp> & Sons"}])
        content = (patched_renderer / "jira" / "index.html").read_text()
        assert "<Corp>" not in content
        assert "&lt;Corp&gt;" in content
        assert "&amp;" in content


class TestGenerateMasterIndexFromXml:
    def test_generates_index_from_xml(self, patched_renderer, write_xml):
        xml = make_xml(
            '<Project id="1" key="MYPROJ" name="My Project" lead="admin" description=""/>',
        )
        path = write_xml(xml)
        generate_master_index(path)
        index = patched_renderer / "jira" / "index.html"
        assert index.exists()
        assert "My Project" in index.read_text()


# ---------------------------------------------------------------------------
# Issue pages
# ---------------------------------------------------------------------------

class TestGenerateIssuePages:
    def test_issue_directory_created(self, patched_renderer, minimal_parsed_data):
        generate_html(*minimal_parsed_data)
        issue_dir = patched_renderer / "browse" / "TEST-1"
        assert issue_dir.is_dir()

    def test_issue_index_html_created(self, patched_renderer, minimal_parsed_data):
        generate_html(*minimal_parsed_data)
        index = patched_renderer / "browse" / "TEST-1" / "index.html"
        assert index.exists()

    def test_issue_contains_key_and_summary(self, patched_renderer, minimal_parsed_data):
        generate_html(*minimal_parsed_data)
        content = (patched_renderer / "browse" / "TEST-1" / "index.html").read_text()
        assert "TEST-1" in content
        assert "First issue" in content

    def test_issue_contains_metadata(self, patched_renderer, minimal_parsed_data):
        generate_html(*minimal_parsed_data)
        content = (patched_renderer / "browse" / "TEST-1" / "index.html").read_text()
        assert "Bug" in content
        assert "Open" in content
        assert "Major" in content
        assert "John Doe" in content

    def test_voter_name_html_escaped(self, patched_renderer, minimal_lookups):
        """Voter display names with HTML special chars must be escaped."""
        issues = {
            "100": {"id": "100", "key": "TEST-1", "project_id": "10", "type": "Bug",
                    "status": "Open", "priority": "Major", "resolution": "Unresolved",
                    "security": "None", "summary": "s", "description": "",
                    "environment": "", "duedate": "", "reporter": "John Doe",
                    "assignee": "John Doe", "created": "", "updated": "",
                    "timeoriginalestimate": "0m", "timeestimate": "0m", "timespent": "0m"},
        }
        voters = defaultdict(list, {"100": ["<Evil>"]})
        data = (minimal_lookups, issues, defaultdict(list), defaultdict(list),
                defaultdict(list), defaultdict(list), defaultdict(list),
                defaultdict(list), defaultdict(list), defaultdict(list),
                defaultdict(list), voters, defaultdict(list))
        generate_html(*data)
        content = (patched_renderer / "browse" / "TEST-1" / "index.html").read_text()
        assert "<Evil>" not in content
        assert "&lt;Evil&gt;" in content

    def test_watcher_name_html_escaped(self, patched_renderer, minimal_lookups):
        """Watcher display names with HTML special chars must be escaped."""
        issues = {
            "100": {"id": "100", "key": "TEST-1", "project_id": "10", "type": "Bug",
                    "status": "Open", "priority": "Major", "resolution": "Unresolved",
                    "security": "None", "summary": "s", "description": "",
                    "environment": "", "duedate": "", "reporter": "John Doe",
                    "assignee": "John Doe", "created": "", "updated": "",
                    "timeoriginalestimate": "0m", "timeestimate": "0m", "timespent": "0m"},
        }
        watchers = defaultdict(list, {"100": ["<Evil>"]})
        data = (minimal_lookups, issues, defaultdict(list), defaultdict(list),
                defaultdict(list), defaultdict(list), defaultdict(list),
                defaultdict(list), defaultdict(list), defaultdict(list),
                defaultdict(list), defaultdict(list), watchers)
        generate_html(*data)
        content = (patched_renderer / "browse" / "TEST-1" / "index.html").read_text()
        assert "<Evil>" not in content
        assert "&lt;Evil&gt;" in content

    def test_issue_filter_generates_only_that_issue(self, patched_renderer, minimal_lookups):
        issues = {
            "100": {"id": "100", "key": "TEST-1", "project_id": "10", "type": "Bug",
                    "status": "Open", "priority": "Major", "resolution": "Unresolved",
                    "security": "None", "summary": "First", "description": "",
                    "environment": "", "duedate": "", "reporter": "John Doe",
                    "assignee": "John Doe", "created": "", "updated": "",
                    "timeoriginalestimate": "0m", "timeestimate": "0m", "timespent": "0m"},
            "101": {"id": "101", "key": "TEST-2", "project_id": "10", "type": "Bug",
                    "status": "Open", "priority": "Major", "resolution": "Unresolved",
                    "security": "None", "summary": "Second", "description": "",
                    "environment": "", "duedate": "", "reporter": "John Doe",
                    "assignee": "John Doe", "created": "", "updated": "",
                    "timeoriginalestimate": "0m", "timeestimate": "0m", "timespent": "0m"},
        }
        data = (minimal_lookups, issues) + (defaultdict(list),) * 11
        generate_html(*data, issue_filter="TEST-1")

        assert (patched_renderer / "browse" / "TEST-1" / "index.html").exists()
        assert not (patched_renderer / "browse" / "TEST-2" / "index.html").exists()


# ---------------------------------------------------------------------------
# Project hub pages
# ---------------------------------------------------------------------------

class TestGenerateProjectHub:
    def test_project_hub_created(self, patched_renderer, minimal_parsed_data):
        generate_html(*minimal_parsed_data)
        hub = patched_renderer / "browse" / "TEST" / "index.html"
        assert hub.exists()

    def test_project_hub_contains_project_name(self, patched_renderer, minimal_parsed_data):
        generate_html(*minimal_parsed_data)
        content = (patched_renderer / "browse" / "TEST" / "index.html").read_text()
        assert "Test Project" in content

    def test_project_hub_lists_issues_sorted(self, patched_renderer, minimal_lookups):
        issues = {
            "102": {"id": "102", "key": "TEST-10", "project_id": "10", "type": "Bug",
                    "status": "Open", "priority": "Major", "resolution": "Unresolved",
                    "security": "None", "summary": "Tenth", "description": "",
                    "environment": "", "duedate": "", "reporter": "John Doe",
                    "assignee": "John Doe", "created": "", "updated": "",
                    "timeoriginalestimate": "0m", "timeestimate": "0m", "timespent": "0m"},
            "100": {"id": "100", "key": "TEST-1", "project_id": "10", "type": "Bug",
                    "status": "Open", "priority": "Major", "resolution": "Unresolved",
                    "security": "None", "summary": "First", "description": "",
                    "environment": "", "duedate": "", "reporter": "John Doe",
                    "assignee": "John Doe", "created": "", "updated": "",
                    "timeoriginalestimate": "0m", "timeestimate": "0m", "timespent": "0m"},
        }
        data = (minimal_lookups, issues) + (defaultdict(list),) * 11
        generate_html(*data)
        content = (patched_renderer / "browse" / "TEST" / "index.html").read_text()
        assert content.index("TEST-1") < content.index("TEST-10")

    def test_project_hub_lists_versions(self, patched_renderer, minimal_parsed_data):
        generate_html(*minimal_parsed_data)
        content = (patched_renderer / "browse" / "TEST" / "index.html").read_text()
        assert "1.0" in content

    def test_release_note_href_uses_amp_entity(self, patched_renderer, minimal_parsed_data):
        """Release note links must use &amp; not raw & to produce valid HTML."""
        generate_html(*minimal_parsed_data)
        content = (patched_renderer / "browse" / "TEST" / "index.html").read_text()
        assert "styleName=Html&version=" not in content
        assert "styleName=Html&amp;version=" in content


# ---------------------------------------------------------------------------
# Component and fix-version pages
# ---------------------------------------------------------------------------

class TestGenerateComponentPages:
    def test_component_page_created(self, patched_renderer, minimal_parsed_data):
        generate_html(*minimal_parsed_data)
        comp_page = patched_renderer / "browse" / "TEST" / "component" / "1" / "index.html"
        assert comp_page.exists()

    def test_component_page_contains_name(self, patched_renderer, minimal_parsed_data):
        generate_html(*minimal_parsed_data)
        content = (patched_renderer / "browse" / "TEST" / "component" / "1" / "index.html").read_text()
        assert "Backend" in content

    def test_component_page_links_back_to_project_hub(self, patched_renderer, minimal_parsed_data):
        generate_html(*minimal_parsed_data)
        content = (patched_renderer / "browse" / "TEST" / "component" / "1" / "index.html").read_text()
        assert "/jira/browse/TEST/index.html" in content

    def test_component_page_links_back_to_master_index(self, patched_renderer, minimal_parsed_data):
        generate_html(*minimal_parsed_data)
        content = (patched_renderer / "browse" / "TEST" / "component" / "1" / "index.html").read_text()
        assert "/jira/index.html" in content


class TestGenerateFixVersionPages:
    def test_fix_version_page_created(self, patched_renderer, minimal_parsed_data):
        generate_html(*minimal_parsed_data)
        v_page = patched_renderer / "browse" / "TEST" / "fixforversion" / "1" / "index.html"
        assert v_page.exists()

    def test_fix_version_page_contains_name(self, patched_renderer, minimal_parsed_data):
        generate_html(*minimal_parsed_data)
        content = (patched_renderer / "browse" / "TEST" / "fixforversion" / "1" / "index.html").read_text()
        assert "1.0" in content

    def test_fix_version_page_links_back_to_project_hub(self, patched_renderer, minimal_parsed_data):
        generate_html(*minimal_parsed_data)
        content = (patched_renderer / "browse" / "TEST" / "fixforversion" / "1" / "index.html").read_text()
        assert "/jira/browse/TEST/index.html" in content

    def test_fix_version_page_links_back_to_master_index(self, patched_renderer, minimal_parsed_data):
        generate_html(*minimal_parsed_data)
        content = (patched_renderer / "browse" / "TEST" / "fixforversion" / "1" / "index.html").read_text()
        assert "/jira/index.html" in content

    def test_release_notes_file_created(self, patched_renderer, minimal_parsed_data):
        generate_html(*minimal_parsed_data)
        rn_files = list((patched_renderer / "secure").glob("ReleaseNote*.htm"))
        assert len(rn_files) == 1

    def test_release_notes_contains_version_name(self, patched_renderer, minimal_parsed_data):
        generate_html(*minimal_parsed_data)
        rn_file = next((patched_renderer / "secure").glob("ReleaseNote*.htm"))
        assert "1.0" in rn_file.read_text()

    def test_release_notes_links_back_to_project_hub(self, patched_renderer, minimal_parsed_data):
        generate_html(*minimal_parsed_data)
        rn_file = next((patched_renderer / "secure").glob("ReleaseNote*.htm"))
        assert "/jira/browse/TEST/index.html" in rn_file.read_text()

    def test_release_notes_links_back_to_master_index(self, patched_renderer, minimal_parsed_data):
        generate_html(*minimal_parsed_data)
        rn_file = next((patched_renderer / "secure").glob("ReleaseNote*.htm"))
        assert "/jira/index.html" in rn_file.read_text()
