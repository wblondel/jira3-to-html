import pytest

from jira_parser.parser import parse_jira_xml
from tests.conftest import make_xml


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def parse(write_xml, *elements):
    """Write XML and parse it, returning the full result tuple."""
    xml = make_xml(*elements)
    path = write_xml(xml)
    return parse_jira_xml(path)


def lookups_of(write_xml, *elements):
    return parse(write_xml, *elements)[0]


def issues_of(write_xml, *elements):
    return parse(write_xml, *elements)[1]


# ---------------------------------------------------------------------------
# Lookups — Pass 1
# ---------------------------------------------------------------------------

class TestUserResolution:
    def test_full_name_resolved(self, write_xml):
        lk = lookups_of(write_xml,
            '<OSUser id="1" name="jdoe"/>',
            '<OSPropertyEntry id="100" entityName="OSUser" entityId="1" propertyKey="fullName" type="5"/>',
            '<OSPropertyString id="100" value="John Doe"/>',
        )
        assert lk["users"]["jdoe"] == "John Doe"

    def test_username_used_as_fallback_when_no_fullname(self, write_xml):
        lk = lookups_of(write_xml,
            '<OSUser id="1" name="jdoe"/>',
        )
        assert lk["users"]["jdoe"] == "jdoe"

    def test_multiple_users_resolved(self, write_xml):
        lk = lookups_of(write_xml,
            '<OSUser id="1" name="alice"/>',
            '<OSUser id="2" name="bob"/>',
            '<OSPropertyEntry id="10" entityName="OSUser" entityId="1" propertyKey="fullName" type="5"/>',
            '<OSPropertyEntry id="11" entityName="OSUser" entityId="2" propertyKey="fullName" type="5"/>',
            '<OSPropertyString id="10" value="Alice Smith"/>',
            '<OSPropertyString id="11" value="Bob Jones"/>',
        )
        assert lk["users"]["alice"] == "Alice Smith"
        assert lk["users"]["bob"] == "Bob Jones"

    def test_non_fullname_property_entries_ignored(self, write_xml):
        lk = lookups_of(write_xml,
            '<OSUser id="1" name="jdoe"/>',
            '<OSPropertyEntry id="100" entityName="OSUser" entityId="1" propertyKey="email" type="5"/>',
            '<OSPropertyString id="100" value="jdoe@example.com"/>',
        )
        # email entry does not set fullName → username used
        assert lk["users"]["jdoe"] == "jdoe"


class TestProjectLookup:
    def test_project_extracted(self, write_xml):
        lk = lookups_of(write_xml,
            '<Project id="10" key="TEST" name="Test Project" lead="jdoe" description="A project"/>',
        )
        p = lk["projects"]["10"]
        assert p["key"] == "TEST"
        assert p["name"] == "Test Project"
        assert p["lead"] == "jdoe"
        assert p["description"] == "A project"

    def test_project_pkey_fallback(self, write_xml):
        lk = lookups_of(write_xml,
            '<Project id="10" pkey="ALT" name="Alt Project" lead="jdoe"/>',
        )
        assert lk["projects"]["10"]["key"] == "ALT"


class TestIssueLookups:
    def test_issue_type_extracted(self, write_xml):
        lk = lookups_of(write_xml, '<IssueType id="1" name="Bug"/>')
        assert lk["issue_types"]["1"] == "Bug"

    def test_status_extracted(self, write_xml):
        lk = lookups_of(write_xml, '<Status id="1" name="Open"/>')
        assert lk["statuses"]["1"] == "Open"

    def test_priority_extracted(self, write_xml):
        lk = lookups_of(write_xml, '<Priority id="2" name="Critical"/>')
        assert lk["priorities"]["2"] == "Critical"

    def test_resolution_extracted(self, write_xml):
        lk = lookups_of(write_xml, '<Resolution id="1" name="Fixed"/>')
        assert lk["resolutions"]["1"] == "Fixed"

    def test_security_level_extracted(self, write_xml):
        lk = lookups_of(write_xml, '<IssueSecurityLevel id="1" name="Internal"/>')
        assert lk["security_levels"]["1"] == "Internal"


class TestVersionAndComponentLookups:
    def test_version_extracted(self, write_xml):
        lk = lookups_of(write_xml, '<Version id="1" project="10" name="1.0"/>')
        assert lk["versions"]["1"]["name"] == "1.0"
        assert lk["versions"]["1"]["project_id"] == "10"

    def test_component_extracted(self, write_xml):
        lk = lookups_of(write_xml, '<Component id="5" project="10" name="Backend"/>')
        assert lk["components"]["5"]["name"] == "Backend"
        assert lk["components"]["5"]["project_id"] == "10"


class TestCustomFieldLookups:
    def test_custom_field_name_extracted(self, write_xml):
        lk = lookups_of(write_xml, '<CustomField id="10" name="Sprint"/>')
        assert lk["custom_fields"]["10"] == "Sprint"

    def test_custom_field_option_value(self, write_xml):
        lk = lookups_of(write_xml,
            '<CustomFieldOption id="99" customfield="10" customfieldconfig="1" sequence="0" value="Yes"/>',
        )
        assert lk["custom_field_options"]["99"] == "Yes"

    def test_custom_field_option_customvalue(self, write_xml):
        lk = lookups_of(write_xml,
            '<CustomFieldOption id="99" customfield="10" customfieldconfig="1" sequence="0" customvalue="Done"/>',
        )
        assert lk["custom_field_options"]["99"] == "Done"


class TestIssueLinkTypeLookup:
    def test_link_type_extracted(self, write_xml):
        lk = lookups_of(write_xml,
            '<IssueLinkType id="1" linkname="Duplicate" inward="is duplicated by" outward="duplicates"/>',
        )
        lt = lk["link_types"]["1"]
        assert lt["name"] == "Duplicate"
        assert lt["inward"] == "is duplicated by"
        assert lt["outward"] == "duplicates"

    def test_subtask_link_type(self, write_xml):
        lk = lookups_of(write_xml,
            '<IssueLinkType id="2" linkname="jira_subtask_link" inward="jira_subtask_inward" outward="jira_subtask_outward"/>',
        )
        assert "subtask" in lk["link_types"]["2"]["name"].lower()


# ---------------------------------------------------------------------------
# Issues — Pass 2
# ---------------------------------------------------------------------------

COMMON_LOOKUPS = "\n".join([
    '<Project id="10" key="TEST" name="Test Project" lead="jdoe" description=""/>',
    '<IssueType id="1" name="Bug"/>',
    '<Status id="1" name="Open"/>',
    '<Priority id="1" name="Major"/>',
    '<OSUser id="1" name="jdoe"/>',
    '<OSPropertyEntry id="100" entityName="OSUser" entityId="1" propertyKey="fullName" type="5"/>',
    '<OSPropertyString id="100" value="John Doe"/>',
])


class TestIssueExtraction:
    def test_basic_fields_extracted(self, write_xml):
        result = parse(write_xml, COMMON_LOOKUPS,
            '<Issue id="100" key="TEST-1" project="10" type="1" status="1" priority="1" '
            'summary="First issue" reporter="jdoe" assignee="jdoe" '
            'created="2024-01-01 10:00:00.0" updated="2024-01-02 10:00:00.0"/>',
        )
        issue = result[1]["100"]
        assert issue["key"] == "TEST-1"
        assert issue["summary"] == "First issue"
        assert issue["type"] == "Bug"
        assert issue["status"] == "Open"
        assert issue["priority"] == "Major"
        assert issue["reporter"] == "John Doe"
        assert issue["assignee"] == "John Doe"

    def test_timestamps_truncated(self, write_xml):
        result = parse(write_xml, COMMON_LOOKUPS,
            '<Issue id="100" key="TEST-1" project="10" type="1" status="1" priority="1" '
            'summary="x" reporter="jdoe" assignee="jdoe" '
            'created="2024-01-01 10:00:00.0" updated="2024-01-02 10:00:00.0"/>',
        )
        issue = result[1]["100"]
        assert issue["created"] == "2024-01-01 10:00:00"
        assert issue["updated"] == "2024-01-02 10:00:00"

    def test_duedate_truncated_to_date(self, write_xml):
        result = parse(write_xml, COMMON_LOOKUPS,
            '<Issue id="100" key="TEST-1" project="10" type="1" status="1" priority="1" '
            'summary="x" reporter="jdoe" assignee="jdoe" '
            'created="2024-01-01 10:00:00.0" updated="2024-01-02 10:00:00.0" '
            'duedate="2024-06-30 00:00:00.0"/>',
        )
        assert result[1]["100"]["duedate"] == "2024-06-30"

    def test_nested_description_cdata(self, write_xml):
        result = parse(write_xml, COMMON_LOOKUPS,
            '<Issue id="100" key="TEST-1" project="10" type="1" status="1" priority="1" '
            'summary="x" reporter="jdoe" assignee="jdoe" '
            'created="2024-01-01 10:00:00.0" updated="2024-01-02 10:00:00.0">'
            '<description><![CDATA[Nested description]]></description>'
            '</Issue>',
        )
        assert result[1]["100"]["description"] == "Nested description"

    def test_environment_attribute(self, write_xml):
        result = parse(write_xml, COMMON_LOOKUPS,
            '<Issue id="100" key="TEST-1" project="10" type="1" status="1" priority="1" '
            'summary="x" reporter="jdoe" assignee="jdoe" environment="staging" '
            'created="2024-01-01 10:00:00.0" updated="2024-01-02 10:00:00.0"/>',
        )
        assert result[1]["100"]["environment"] == "staging"

    def test_resolution_resolved(self, write_xml):
        result = parse(write_xml, COMMON_LOOKUPS,
            '<Resolution id="1" name="Fixed"/>',
            '<Issue id="100" key="TEST-1" project="10" type="1" status="1" priority="1" '
            'resolution="1" summary="x" reporter="jdoe" assignee="jdoe" '
            'created="2024-01-01 10:00:00.0" updated="2024-01-02 10:00:00.0"/>',
        )
        assert result[1]["100"]["resolution"] == "Fixed"

    def test_security_level_resolved(self, write_xml):
        result = parse(write_xml, COMMON_LOOKUPS,
            '<IssueSecurityLevel id="1" name="Internal"/>',
            '<Issue id="100" key="TEST-1" project="10" type="1" status="1" priority="1" '
            'security="1" summary="x" reporter="jdoe" assignee="jdoe" '
            'created="2024-01-01 10:00:00.0" updated="2024-01-02 10:00:00.0"/>',
        )
        assert result[1]["100"]["security"] == "Internal"

    def test_time_tracking_formatted(self, write_xml):
        result = parse(write_xml, COMMON_LOOKUPS,
            '<Issue id="100" key="TEST-1" project="10" type="1" status="1" priority="1" '
            'summary="x" reporter="jdoe" assignee="jdoe" '
            'timeoriginalestimate="3600" timeestimate="1800" timespent="1800" '
            'created="2024-01-01 10:00:00.0" updated="2024-01-02 10:00:00.0"/>',
        )
        issue = result[1]["100"]
        assert issue["timeoriginalestimate"] == "1h"
        assert issue["timeestimate"] == "30m"
        assert issue["timespent"] == "30m"


class TestAssociations:
    def test_fix_version_associated(self, write_xml):
        result = parse(write_xml, COMMON_LOOKUPS,
            '<Version id="1" project="10" name="1.0"/>',
            '<Issue id="100" key="TEST-1" project="10" type="1" status="1" priority="1" '
            'summary="x" reporter="jdoe" assignee="jdoe" '
            'created="2024-01-01 10:00:00.0" updated="2024-01-02 10:00:00.0"/>',
            '<NodeAssociation sourceNodeId="100" sourceNodeEntity="Issue" '
            'sinkNodeId="1" sinkNodeEntity="Version" associationType="IssueFixVersion"/>',
        )
        fix_versions = result[9]
        assert "1" in fix_versions["100"]

    def test_component_associated(self, write_xml):
        result = parse(write_xml, COMMON_LOOKUPS,
            '<Component id="5" project="10" name="Backend"/>',
            '<Issue id="100" key="TEST-1" project="10" type="1" status="1" priority="1" '
            'summary="x" reporter="jdoe" assignee="jdoe" '
            'created="2024-01-01 10:00:00.0" updated="2024-01-02 10:00:00.0"/>',
            '<NodeAssociation sourceNodeId="100" sourceNodeEntity="Issue" '
            'sinkNodeId="5" sinkNodeEntity="Component" associationType="IssueComponent"/>',
        )
        issue_components = result[10]
        assert "5" in issue_components["100"]

    def test_voter_associated(self, write_xml):
        result = parse(write_xml, COMMON_LOOKUPS,
            '<Issue id="100" key="TEST-1" project="10" type="1" status="1" priority="1" '
            'summary="x" reporter="jdoe" assignee="jdoe" '
            'created="2024-01-01 10:00:00.0" updated="2024-01-02 10:00:00.0"/>',
            '<UserAssociation sourceName="jdoe" sinkNodeId="100" '
            'sinkNodeEntity="Issue" associationType="VoteIssue"/>',
        )
        voters = result[11]
        assert "John Doe" in voters["100"]

    def test_watcher_associated(self, write_xml):
        result = parse(write_xml, COMMON_LOOKUPS,
            '<Issue id="100" key="TEST-1" project="10" type="1" status="1" priority="1" '
            'summary="x" reporter="jdoe" assignee="jdoe" '
            'created="2024-01-01 10:00:00.0" updated="2024-01-02 10:00:00.0"/>',
            '<UserAssociation sourceName="jdoe" sinkNodeId="100" '
            'sinkNodeEntity="Issue" associationType="WatchIssue"/>',
        )
        watchers = result[12]
        assert "John Doe" in watchers["100"]


class TestIssueLinks:
    def test_regular_link_bidirectional(self, write_xml):
        result = parse(write_xml, COMMON_LOOKUPS,
            '<IssueLinkType id="1" linkname="Duplicate" inward="is duplicated by" outward="duplicates"/>',
            '<Issue id="100" key="TEST-1" project="10" type="1" status="1" priority="1" '
            'summary="x" reporter="jdoe" assignee="jdoe" '
            'created="2024-01-01 10:00:00.0" updated="2024-01-02 10:00:00.0"/>',
            '<Issue id="101" key="TEST-2" project="10" type="1" status="1" priority="1" '
            'summary="y" reporter="jdoe" assignee="jdoe" '
            'created="2024-01-01 10:00:00.0" updated="2024-01-02 10:00:00.0"/>',
            '<IssueLink id="1" linktype="1" source="100" destination="101"/>',
        )
        issue_links = result[7]
        src_links = [l["type"] for l in issue_links["100"]]
        dst_links = [l["type"] for l in issue_links["101"]]
        assert "duplicates" in src_links
        assert "is duplicated by" in dst_links

    def test_subtask_link(self, write_xml):
        result = parse(write_xml, COMMON_LOOKUPS,
            '<IssueLinkType id="2" linkname="jira_subtask_link" '
            'inward="jira_subtask_inward" outward="jira_subtask_outward"/>',
            '<Issue id="100" key="TEST-1" project="10" type="1" status="1" priority="1" '
            'summary="parent" reporter="jdoe" assignee="jdoe" '
            'created="2024-01-01 10:00:00.0" updated="2024-01-02 10:00:00.0"/>',
            '<Issue id="101" key="TEST-2" project="10" type="1" status="1" priority="1" '
            'summary="child" reporter="jdoe" assignee="jdoe" '
            'created="2024-01-01 10:00:00.0" updated="2024-01-02 10:00:00.0"/>',
            '<IssueLink id="1" linktype="2" source="100" destination="101"/>',
        )
        subtasks = result[8]
        assert "101" in subtasks["100"]


class TestComments:
    def test_inline_body_attribute(self, write_xml):
        result = parse(write_xml, COMMON_LOOKUPS,
            '<Issue id="100" key="TEST-1" project="10" type="1" status="1" priority="1" '
            'summary="x" reporter="jdoe" assignee="jdoe" '
            'created="2024-01-01 10:00:00.0" updated="2024-01-02 10:00:00.0"/>',
            '<Action id="1" issue="100" author="jdoe" type="comment" '
            'body="Inline comment" created="2024-01-01 11:00:00.0"/>',
        )
        comments = result[2]
        assert len(comments["100"]) == 1
        assert comments["100"][0]["body"] == "Inline comment"
        assert comments["100"][0]["author"] == "John Doe"

    def test_nested_body_cdata(self, write_xml):
        result = parse(write_xml, COMMON_LOOKUPS,
            '<Issue id="100" key="TEST-1" project="10" type="1" status="1" priority="1" '
            'summary="x" reporter="jdoe" assignee="jdoe" '
            'created="2024-01-01 10:00:00.0" updated="2024-01-02 10:00:00.0"/>',
            '<Action id="1" issue="100" author="jdoe" type="comment" '
            'created="2024-01-01 11:00:00.0"><body><![CDATA[Nested body]]></body></Action>',
        )
        comments = result[2]
        assert comments["100"][0]["body"] == "Nested body"

    def test_comments_sorted_by_created(self, write_xml):
        result = parse(write_xml, COMMON_LOOKUPS,
            '<Issue id="100" key="TEST-1" project="10" type="1" status="1" priority="1" '
            'summary="x" reporter="jdoe" assignee="jdoe" '
            'created="2024-01-01 10:00:00.0" updated="2024-01-02 10:00:00.0"/>',
            '<Action id="2" issue="100" author="jdoe" type="comment" '
            'body="Second" created="2024-01-01 12:00:00.0"/>',
            '<Action id="1" issue="100" author="jdoe" type="comment" '
            'body="First" created="2024-01-01 11:00:00.0"/>',
        )
        comments = result[2]["100"]
        assert comments[0]["body"] == "First"
        assert comments[1]["body"] == "Second"

    def test_non_comment_actions_ignored(self, write_xml):
        result = parse(write_xml, COMMON_LOOKUPS,
            '<Issue id="100" key="TEST-1" project="10" type="1" status="1" priority="1" '
            'summary="x" reporter="jdoe" assignee="jdoe" '
            'created="2024-01-01 10:00:00.0" updated="2024-01-02 10:00:00.0"/>',
            '<Action id="1" issue="100" author="jdoe" type="worklog" '
            'body="Work log action" created="2024-01-01 11:00:00.0"/>',
        )
        comments = result[2]
        assert len(comments["100"]) == 0


class TestCustomFieldValues:
    def test_stringvalue_extracted(self, write_xml):
        result = parse(write_xml, COMMON_LOOKUPS,
            '<CustomField id="10" name="Environment"/>',
            '<Issue id="100" key="TEST-1" project="10" type="1" status="1" priority="1" '
            'summary="x" reporter="jdoe" assignee="jdoe" '
            'created="2024-01-01 10:00:00.0" updated="2024-01-02 10:00:00.0"/>',
            '<CustomFieldValue id="1" issue="100" customfield="10" stringvalue="Production"/>',
        )
        cf = result[4]["100"]
        assert any(v["name"] == "Environment" and v["value"] == "Production" for v in cf)

    def test_textvalue_attribute_extracted(self, write_xml):
        result = parse(write_xml, COMMON_LOOKUPS,
            '<CustomField id="10" name="Notes"/>',
            '<Issue id="100" key="TEST-1" project="10" type="1" status="1" priority="1" '
            'summary="x" reporter="jdoe" assignee="jdoe" '
            'created="2024-01-01 10:00:00.0" updated="2024-01-02 10:00:00.0"/>',
            '<CustomFieldValue id="1" issue="100" customfield="10" textvalue="Some notes"/>',
        )
        cf = result[4]["100"]
        assert any(v["value"] == "Some notes" for v in cf)

    def test_option_value_resolved(self, write_xml):
        result = parse(write_xml, COMMON_LOOKUPS,
            '<CustomField id="10" name="Status CF"/>',
            '<CustomFieldOption id="99" customfield="10" customfieldconfig="1" sequence="0" value="Approved"/>',
            '<Issue id="100" key="TEST-1" project="10" type="1" status="1" priority="1" '
            'summary="x" reporter="jdoe" assignee="jdoe" '
            'created="2024-01-01 10:00:00.0" updated="2024-01-02 10:00:00.0"/>',
            '<CustomFieldValue id="1" issue="100" customfield="10" stringvalue="99"/>',
        )
        cf = result[4]["100"]
        assert any(v["value"] == "Approved" for v in cf)


class TestWorklogs:
    def test_worklog_extracted(self, write_xml):
        result = parse(write_xml, COMMON_LOOKUPS,
            '<Issue id="100" key="TEST-1" project="10" type="1" status="1" priority="1" '
            'summary="x" reporter="jdoe" assignee="jdoe" '
            'created="2024-01-01 10:00:00.0" updated="2024-01-02 10:00:00.0"/>',
            '<Worklog id="1" issue="100" author="jdoe" created="2024-01-01 13:00:00.0" '
            'timeworked="3600" body="Work done"/>',
        )
        wl = result[5]["100"]
        assert len(wl) == 1
        assert wl[0]["author"] == "John Doe"
        assert wl[0]["time"] == "1h"
        assert wl[0]["body"] == "Work done"

    def test_worklogs_sorted_by_created(self, write_xml):
        result = parse(write_xml, COMMON_LOOKUPS,
            '<Issue id="100" key="TEST-1" project="10" type="1" status="1" priority="1" '
            'summary="x" reporter="jdoe" assignee="jdoe" '
            'created="2024-01-01 10:00:00.0" updated="2024-01-02 10:00:00.0"/>',
            '<Worklog id="2" issue="100" author="jdoe" created="2024-01-01 14:00:00.0" '
            'timeworked="1800" body="Later work"/>',
            '<Worklog id="1" issue="100" author="jdoe" created="2024-01-01 13:00:00.0" '
            'timeworked="3600" body="Earlier work"/>',
        )
        wl = result[5]["100"]
        assert wl[0]["body"] == "Earlier work"
        assert wl[1]["body"] == "Later work"


class TestHistory:
    def test_history_extracted(self, write_xml):
        result = parse(write_xml, COMMON_LOOKUPS,
            '<Issue id="100" key="TEST-1" project="10" type="1" status="1" priority="1" '
            'summary="x" reporter="jdoe" assignee="jdoe" '
            'created="2024-01-01 10:00:00.0" updated="2024-01-02 10:00:00.0"/>',
            '<ChangeGroup id="1" issue="100" author="jdoe" created="2024-01-01 14:00:00.0"/>',
            '<ChangeItem id="1" group="1" field="status" oldstring="Open" newstring="In Progress"/>',
        )
        history = result[6]["100"]
        assert len(history) == 1
        assert history[0]["field"] == "status"
        assert history[0]["old"] == "Open"
        assert history[0]["new"] == "In Progress"
        assert history[0]["author"] == "John Doe"

    def test_orphan_change_item_ignored(self, write_xml):
        result = parse(write_xml, COMMON_LOOKUPS,
            '<Issue id="100" key="TEST-1" project="10" type="1" status="1" priority="1" '
            'summary="x" reporter="jdoe" assignee="jdoe" '
            'created="2024-01-01 10:00:00.0" updated="2024-01-02 10:00:00.0"/>',
            '<ChangeItem id="1" group="999" field="status" oldstring="Open" newstring="Closed"/>',
        )
        history = result[6]
        assert len(history["100"]) == 0

    def test_history_sorted_by_created(self, write_xml):
        result = parse(write_xml, COMMON_LOOKUPS,
            '<Issue id="100" key="TEST-1" project="10" type="1" status="1" priority="1" '
            'summary="x" reporter="jdoe" assignee="jdoe" '
            'created="2024-01-01 10:00:00.0" updated="2024-01-02 10:00:00.0"/>',
            '<ChangeGroup id="2" issue="100" author="jdoe" created="2024-01-02 10:00:00.0"/>',
            '<ChangeGroup id="1" issue="100" author="jdoe" created="2024-01-01 10:00:00.0"/>',
            '<ChangeItem id="2" group="2" field="priority" oldstring="Major" newstring="Minor"/>',
            '<ChangeItem id="1" group="1" field="status" oldstring="Open" newstring="Closed"/>',
        )
        history = result[6]["100"]
        assert history[0]["field"] == "status"
        assert history[1]["field"] == "priority"


class TestAttachments:
    def test_attachment_extracted(self, write_xml):
        result = parse(write_xml, COMMON_LOOKUPS,
            '<Issue id="100" key="TEST-1" project="10" type="1" status="1" priority="1" '
            'summary="x" reporter="jdoe" assignee="jdoe" '
            'created="2024-01-01 10:00:00.0" updated="2024-01-02 10:00:00.0"/>',
            '<FileAttachment id="1" issue="100" filename="report.pdf"/>',
        )
        attachments = result[3]["100"]
        assert len(attachments) == 1
        assert attachments[0]["id"] == "1"
        assert attachments[0]["filename"] == "report.pdf"
