import xml.etree.ElementTree as ET
from collections import defaultdict

from .utils import format_time


def parse_jira_xml(xml_path):
    print("Building complete relational lookups (Users, Security, Projects)...")

    lookups = {
        "projects": {},
        "issue_types": {},
        "statuses": {},
        "priorities": {},
        "resolutions": {},
        "custom_fields": {},
        "custom_field_options": {},
        "link_types": {},
        "versions": {},
        "components": {},
        "users": {},
        "security_levels": {},
    }

    # Pass 1: Streaming XML to extract Lookups to save memory
    # Temporary dicts to resolve OSUser fullName via OSPropertyEntry + OSPropertyString
    _osuser_name_by_id = {}          # osuser_id -> username
    _fullname_entry_by_userid = {}   # osuser_id -> OSPropertyEntry id
    _fullname_by_entry_id = {}       # OSPropertyEntry id -> full name string

    context = ET.iterparse(xml_path, events=("start", "end"))
    _, root = next(context)
    for event, elem in context:
        if event == "end":
            if elem.tag == "OSUser":
                _osuser_name_by_id[elem.get("id")] = elem.get("name", "")
            elif elem.tag == "OSPropertyEntry":
                if elem.get("entityName") == "OSUser" and elem.get("propertyKey") == "fullName":
                    _fullname_entry_by_userid[elem.get("entityId")] = elem.get("id")
            elif elem.tag == "OSPropertyString":
                _fullname_by_entry_id[elem.get("id")] = elem.get("value", "")
            elif elem.tag == "IssueSecurityLevel":
                lookups["security_levels"][elem.get("id")] = elem.get("name")
            elif elem.tag == "Project":
                lookups["projects"][elem.get("id")] = {
                    "key": elem.get("key") or elem.get("pkey"),
                    "name": elem.get("name"),
                    "lead": elem.get("lead"),
                    "description": elem.get("description", ""),
                }
            elif elem.tag == "IssueType":
                lookups["issue_types"][elem.get("id")] = elem.get("name")
            elif elem.tag == "Status":
                lookups["statuses"][elem.get("id")] = elem.get("name")
            elif elem.tag == "Priority":
                lookups["priorities"][elem.get("id")] = elem.get("name")
            elif elem.tag == "Resolution":
                lookups["resolutions"][elem.get("id")] = elem.get("name")
            elif elem.tag == "CustomField":
                lookups["custom_fields"][elem.get("id")] = elem.get("name")
            elif elem.tag == "CustomFieldOption":
                lookups["custom_field_options"][elem.get("id")] = (
                    elem.get("customvalue") or elem.get("value") or ""
                )
            elif elem.tag == "Version":
                lookups["versions"][elem.get("id")] = {
                    "name": elem.get("name"),
                    "project_id": elem.get("project"),
                }
            elif elem.tag == "Component":
                lookups["components"][elem.get("id")] = {
                    "name": elem.get("name"),
                    "project_id": elem.get("project"),
                }
            elif elem.tag == "IssueLinkType":
                lookups["link_types"][elem.get("id")] = {
                    "outward": elem.get("outward"),
                    "inward": elem.get("inward"),
                    "name": elem.get("linkname", elem.get("name", "")),
                }

            elem.clear()
            root.clear()

    # Resolve OSUser full names after Pass 1
    for osuser_id, username in _osuser_name_by_id.items():
        entry_id = _fullname_entry_by_userid.get(osuser_id)
        fullname = _fullname_by_entry_id.get(entry_id) if entry_id else None
        lookups["users"][username] = fullname or username

    def get_user(username):
        return lookups["users"].get(username, username)

    issues = {}
    comments = defaultdict(list)
    attachments = defaultdict(list)
    custom_values = defaultdict(list)
    worklogs = defaultdict(list)
    history_groups = {}
    history_items = defaultdict(list)
    issue_links = defaultdict(list)
    subtasks = defaultdict(list)
    fix_versions = defaultdict(list)
    issue_components = defaultdict(list)
    voters = defaultdict(list)
    watchers = defaultdict(list)

    # Pass 2: Extract Ticket Data & Associations
    print("Extracting Issues, Links, Time Tracking, and Associations...")

    context = ET.iterparse(xml_path, events=("start", "end"))
    _, root = next(context)
    for event, elem in context:
        if event == "end":
            if elem.tag == "Issue":
                iid = elem.get("id")

                desc_tag = elem.find("description")
                env_tag = elem.find("environment")
                desc_text = "".join(desc_tag.itertext()).strip() if desc_tag is not None else ""
                env_text = "".join(env_tag.itertext()).strip() if env_tag is not None else ""

                if iid not in issues:
                    issues[iid] = {}

                issues[iid].update({
                    "id": iid,
                    "key": elem.get("key") or elem.get("pkey"),
                    "project_id": elem.get("project"),
                    "type": lookups["issue_types"].get(
                        elem.get("type") or elem.get("issuetype"), "Unknown"
                    ),
                    "status": lookups["statuses"].get(
                        elem.get("status") or elem.get("issuestatus"), "Unknown"
                    ),
                    "priority": lookups["priorities"].get(elem.get("priority"), "None"),
                    "resolution": lookups["resolutions"].get(
                        elem.get("resolution"), "Unresolved"
                    ),
                    "security": lookups["security_levels"].get(
                        elem.get("security"), "None"
                    ),
                    "summary": elem.get("summary", "No Summary"),
                    "description": elem.get("description") or desc_text,
                    "environment": elem.get("environment") or env_text,
                    "duedate": elem.get("duedate", "")[:10]
                    if elem.get("duedate")
                    else "",
                    "timeoriginalestimate": format_time(
                        elem.get("timeoriginalestimate")
                    ),
                    "timeestimate": format_time(elem.get("timeestimate")),
                    "timespent": format_time(elem.get("timespent")),
                    "reporter": get_user(elem.get("reporter")),
                    "assignee": get_user(elem.get("assignee")),
                    "created": elem.get("created", "")[:19],
                    "updated": elem.get("updated", "")[:19],
                })

            elif elem.tag == "UserAssociation":
                assoc_type = elem.get("associationType")
                user_display = get_user(elem.get("sourceName"))

                if assoc_type == "VoteIssue":
                    voters[elem.get("sinkNodeId")].append(user_display)
                elif assoc_type == "WatchIssue":
                    watchers[elem.get("sinkNodeId")].append(user_display)

            elif elem.tag == "NodeAssociation":
                assoc_type = elem.get("associationType")

                if assoc_type == "IssueFixVersion":
                    fix_versions[elem.get("sourceNodeId")].append(
                        elem.get("sinkNodeId")
                    )
                elif assoc_type == "IssueComponent":
                    issue_components[elem.get("sourceNodeId")].append(
                        elem.get("sinkNodeId")
                    )

            elif elem.tag == "IssueLink":
                linktype = elem.get("linktype")
                if linktype in lookups["link_types"]:
                    l_type = lookups["link_types"][linktype]
                    src = elem.get("source")
                    dst = elem.get("destination")

                    if "subtask" in l_type["name"].lower():
                        subtasks[src].append(dst)
                    else:
                        issue_links[src].append(
                            {"type": l_type["outward"], "target_id": dst}
                        )
                        issue_links[dst].append(
                            {"type": l_type["inward"], "target_id": src}
                        )

            elif elem.tag == "FileAttachment":
                attachments[elem.get("issue")].append(
                    {"id": elem.get("id"), "filename": elem.get("filename", "unknown")}
                )
            elif elem.tag == "Action" and elem.get("type") == "comment":
                body_tag = elem.find("body")
                body_text = "".join(body_tag.itertext()).strip() if body_tag is not None else ""

                comments[elem.get("issue")].append(
                    {
                        "_id": elem.get("id"),
                        "author": get_user(elem.get("author")),
                        "created": elem.get("created", "")[:19],
                        "body": elem.get("body") or body_text,
                    }
                )
            elif elem.tag == "CustomFieldValue":
                issue_id = elem.get("issue")
                cf_name = lookups["custom_fields"].get(
                    elem.get("customfield"), "Unknown Field"
                )

                textvalue_tag = elem.find("textvalue")
                val = (
                    elem.get("stringvalue")
                    or elem.get("textvalue")
                    or (textvalue_tag.text if textvalue_tag is not None else "")
                    or elem.get("numbervalue")
                    or elem.get("datevalue")
                    or ""
                )

                if val in lookups["custom_field_options"]:
                    val = lookups["custom_field_options"][val]

                custom_values[issue_id].append({"name": cf_name, "value": val})
            elif elem.tag == "Worklog":
                body_tag = elem.find("body")
                body_text = "".join(body_tag.itertext()).strip() if body_tag is not None else ""

                worklogs[elem.get("issue")].append(
                    {
                        "_id": elem.get("id"),
                        "author": get_user(elem.get("author")),
                        "created": elem.get("created", "")[:19],
                        "time": format_time(elem.get("timeworked")),
                        "body": elem.get("body") or body_text,
                    }
                )
            elif elem.tag == "ChangeGroup":
                history_groups[elem.get("id")] = {
                    "issue": elem.get("issue"),
                    "author": get_user(elem.get("author")),
                    "created": elem.get("created", "")[:19],
                }
            elif elem.tag == "ChangeItem":
                group_id = elem.get("group")
                if group_id in history_groups:
                    old_tag = elem.find("oldstring")
                    new_tag = elem.find("newstring")
                    history_items[history_groups[group_id]["issue"]].append(
                        {
                            "author": history_groups[group_id]["author"],
                            "created": history_groups[group_id]["created"],
                            "field": elem.get("field", "Unknown"),
                            "old": elem.get("oldstring") or (old_tag.text if old_tag is not None else "") or "empty",
                            "new": elem.get("newstring") or (new_tag.text if new_tag is not None else "") or "empty",
                        }
                    )

            if elem.tag in {"Issue", "Action", "Worklog", "CustomFieldValue", "ChangeGroup", "ChangeItem", "UserAssociation", "NodeAssociation", "IssueLink", "FileAttachment"}:
                elem.clear()
                root.clear()

    print("Sorting timeline data...")
    for issue_id in comments:
        comments[issue_id].sort(key=lambda x: x.get("created", ""))

    for issue_id in worklogs:
        worklogs[issue_id].sort(key=lambda x: x.get("created", ""))

    for issue_id in history_items:
        history_items[issue_id].sort(key=lambda x: x.get("created", ""))

    return (
        lookups,
        issues,
        comments,
        attachments,
        custom_values,
        worklogs,
        history_items,
        issue_links,
        subtasks,
        fix_versions,
        issue_components,
        voters,
        watchers,
    )
