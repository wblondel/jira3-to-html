import xml.etree.ElementTree as ET
import os
import re
import html
import shutil
from collections import defaultdict

# --- Configuration ---
XML_FILE = "export-202603051532.xml"
OUTPUT_DIR = "output/"
ATTACHMENTS_RAW_DIR = "attachments/"

BROWSE_DIR = os.path.join(OUTPUT_DIR, "jira", "browse")
SECURE_DIR = os.path.join(OUTPUT_DIR, "jira", "secure")
ATTACH_DIR = os.path.join(SECURE_DIR, "attachments")


def setup_directories():
    os.makedirs(BROWSE_DIR, exist_ok=True)
    os.makedirs(ATTACH_DIR, exist_ok=True)


def format_time(seconds_str):
    if not seconds_str or seconds_str == "0":
        return "0m"
    try:
        sec = int(seconds_str)
        hours, remainder = divmod(sec, 3600)
        minutes, _ = divmod(remainder, 60)
        if hours > 0 and minutes > 0:
            return f"{hours}h {minutes}m"
        elif hours > 0:
            return f"{hours}h"
        else:
            return f"{minutes}m"
    except ValueError:
        return seconds_str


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
                # Maps Dropdown/Checkbox ids to real Option Values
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
        if event == "start":
            pass                
        elif event == "end":
            if elem.tag == "Issue":
                iid = elem.get("id")

                # Extract nested metadata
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

            # Voters and Watchers
            elif elem.tag == "UserAssociation":
                assoc_type = elem.get("associationType")
                user_display = get_user(elem.get("sourceName"))

                if assoc_type == "VoteIssue":
                    voters[elem.get("sinkNodeId")].append(user_display)
                elif assoc_type == "WatchIssue":
                    watchers[elem.get("sinkNodeId")].append(user_display)

            # Fix Versions and Components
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

            # Issue Links & Subtasks
            elif elem.tag == "IssueLink":
                linktype = elem.get("linktype")
                if linktype in lookups["link_types"]:
                    l_type = lookups["link_types"][linktype]
                    src = elem.get("source")
                    dst = elem.get("destination")

                    if "subtask" in l_type["name"].lower():
                        subtasks[src].append(dst)  # src is parent, dst is child
                    else:
                        issue_links[src].append(
                            {"type": l_type["outward"], "target_id": dst}
                        )
                        issue_links[dst].append(
                            {"type": l_type["inward"], "target_id": src}
                        )

            # Attachments, Comments, Custom Fields, Worklogs, History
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

                # Check option maps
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


def format_text(text, project_key_pattern):
    if not text:
        return ""

    text = html.escape(str(text)).replace("\n", "<br>")

    if project_key_pattern:
        text = project_key_pattern.sub(r'<a href="/jira/browse/\1">\1</a>', text)

    return text


def generate_html(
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
):
    print("Generating Complete HTML Archive...")
    project_keys = [p["key"] for p in lookups["projects"].values() if p.get("key")]

    if project_keys:
        project_key_pattern = re.compile(
            rf"\b({'|'.join(re.escape(k) for k in project_keys)})-\d+\b"
        )
    else:
        project_key_pattern = None

    issue_template = """<!DOCTYPE html><html><head><meta charset="UTF-8"><title>{key} - {summary}</title><style>body {{ font-family: sans-serif; margin: 40px auto; max-width: 1200px; line-height: 1.6; color: #333; }} .header {{ border-bottom: 2px solid #dfe1e6; padding-bottom: 10px; margin-bottom: 20px; }} .grid {{ display: grid; grid-template-columns: 3fr 1fr; gap: 20px; }} .side-col {{ background: #f4f5f7; padding: 15px; border-radius: 5px; font-size: 0.9em; }} .box {{ border: 1px solid #dfe1e6; padding: 15px; margin-top: 15px; border-radius: 5px; }} .attachment {{ background: #e3fcef; padding: 5px; border-radius: 3px; border: 1px solid #006644; }} .subtask-list {{ background: #fff; border: 1px solid #ccc; padding: 10px; border-radius: 5px; margin-bottom: 15px; }} a {{ color: #0052cc; text-decoration: none; }} table {{ width: 100%; border-collapse: collapse; }} td {{ padding: 4px 0; border-bottom: 1px solid #eee; }}</style></head><body>
        <div class="header"><a href="/jira/index.html">&larr; Master Index</a> | <a href="/jira/browse/{project_key}/index.html">Project Hub</a><h1>[{key}] {summary}</h1></div>
        <div class="grid"><div class="main-col">
            {environment_html}
            <h3>Description</h3><div>{description}</div>
            {subtasks_html}
            {issue_links_html}
            <h3>Attachments</h3><div>{attachments_html}</div>
            <h3>Comments</h3><div>{comments_html}</div>
            <h3>Worklogs</h3><div>{worklogs_html}</div>
            <h3>History</h3><div class="box">{history_html}</div>
        </div>
        <div class="side-col">
            <strong>Type:</strong> {type} <br><strong>Status:</strong> {status} <br><strong>Priority:</strong> {priority} <br><strong>Resolution:</strong> {resolution} <br><strong>Security Level:</strong> {security} <br><hr>
            <strong>Fix Version(s):</strong> {versions_html} <br><strong>Component(s):</strong> {components_html} <br><hr>
            <strong>Reporter:</strong> {reporter} <br><strong>Assignee:</strong> {assignee} <br><strong>Voters:</strong> {voters} <br><strong>Watchers:</strong> {watchers} <br><hr>
            <strong>Created:</strong> {created} <br><strong>Updated:</strong> {updated} <br><strong>Due Date:</strong> {duedate} <br><hr>
            <h3>Time Tracking</h3>
            <strong>Original Estimate:</strong> {timeoriginalestimate} <br><strong>Remaining Estimate:</strong> {timeestimate} <br><strong>Time Spent:</strong> {timespent} <br><hr>
            <h3>Custom Fields</h3><table>{custom_fields_html}</table>
        </div></div></body></html>"""

    list_template = """<!DOCTYPE html><html><head><meta charset="UTF-8"><title>{title}</title><style>body {{ font-family: sans-serif; margin: 40px auto; max-width: 800px; line-height: 1.6; color: #333; }} a {{ color: #0052cc; text-decoration: none; }} .rn-btn {{ display: inline-block; margin-bottom: 20px; background: #f4f5f7; padding: 8px 12px; border-radius: 4px; border: 1px solid #ccc; font-weight: bold; }}</style></head><body><a href="/jira/index.html">&larr; Master Index</a><h1>{title}</h1>{extra_html}<ul>{list_html}</ul></body></html>"""

    release_notes_template = """<!DOCTYPE html><html><head><meta charset="UTF-8"><title>Release Notes - {project_key} {version_name}</title><style>body {{ font-family: sans-serif; margin: 40px auto; max-width: 800px; line-height: 1.6; color: #333; }} a {{ color: #0052cc; text-decoration: none; }} h2 {{ border-bottom: 1px solid #ccc; padding-bottom: 5px; margin-top: 30px; }}</style></head><body><a href="/jira/index.html">&larr; Master Index</a><h1>Release Notes - {project_key} - Version {version_name}</h1>{content_html}</body></html>"""

    # --- 1. Generate Issues ---
    project_issue_lists = defaultdict(list)
    for issue_id, issue in issues.items():
        key = issue.get("key")
        if not key:
            continue

        project_key = key.split("-")[0]
        project_issue_lists[project_key].append(issue)

        # Sidebar formatting
        v_ids = fix_versions.get(issue_id, [])
        v_html = (
            ", ".join(
                [
                    f"<a href='/jira/browse/{project_key}/fixforversion/{v}/index.html'>{html.escape(str(lookups['versions'].get(v, dict()).get('name', 'Unknown') or 'Unknown'))}</a>"
                    for v in v_ids
                ]
            )
            or "<em>None</em>"
        )
        c_ids = issue_components.get(issue_id, [])
        c_html = (
            ", ".join(
                [
                    f"<a href='/jira/browse/{project_key}/component/{c}/index.html'>{html.escape(str(lookups['components'].get(c, dict()).get('name', 'Unknown') or 'Unknown'))}</a>"
                    for c in c_ids
                ]
            )
            or "<em>None</em>"
        )

        env_html = (
            f"<div class='box'><strong>Environment:</strong><br>{format_text(issue['environment'], project_key_pattern)}</div>"
            if issue["environment"]
            else ""
        )

        # Subtasks
        st_ids = subtasks.get(issue_id, [])
        st_html = ""
        if st_ids:
            st_html = (
                "<h3>Sub-Tasks</h3><ul class='subtask-list'>"
                + "".join(
                    [
                        f"<li><a href='/jira/browse/{issues.get(child, {}).get('key', '')}'>[{issues.get(child, {}).get('key', '')}] {html.escape(str(issues.get(child, {}).get('summary', '') or ''))}</a> ({html.escape(str(issues.get(child, {}).get('status', '') or 'Unknown'))})</li>"
                        for child in st_ids
                        if child in issues
                    ]
                )
                + "</ul>"
            )

        # Issue Links
        il_list = issue_links.get(issue_id, [])
        il_html = (
            "<h3>Issue Links</h3><ul>"
            + "".join(
                [
                    f"<li>{html.escape(str(l['type']))} <a href='/jira/browse/{issues.get(l['target_id'], {}).get('key', '')}'>[{issues.get(l['target_id'], {}).get('key', '')}]</a></li>"
                    for l in il_list
                    if l["target_id"] in issues
                ]
            )
            + "</ul>"
            if il_list
            else ""
        )

        project_name = project_key
        for p in lookups["projects"].values():
            if p.get("key") == project_key:
                project_name = p.get("name") or project_key
                break

        # Remaining HTML generation
        atts_html = ""
        for a in attachments.get(issue_id, []):
            filename_str = str(a["filename"] or "unknown")
            safe_fname = html.escape(filename_str)
            att_id = a["id"]
            
            # Possible paths in various raw attachment backup structures
            possible_paths = [
                os.path.join(ATTACHMENTS_RAW_DIR, project_key, key, att_id),
                os.path.join(ATTACHMENTS_RAW_DIR, project_name, key, att_id),
                os.path.join(ATTACHMENTS_RAW_DIR, project_key, key, filename_str),
                os.path.join(ATTACHMENTS_RAW_DIR, project_name, key, filename_str),
                os.path.join(ATTACHMENTS_RAW_DIR, project_key, key, f"{att_id}_{filename_str}"),
                os.path.join(ATTACHMENTS_RAW_DIR, project_name, key, f"{att_id}_{filename_str}")
            ]
            
            source_path = None
            for p in possible_paths:
                if os.path.exists(p):
                    source_path = p
                    break

            if source_path:
                dest_folder = os.path.join(ATTACH_DIR, att_id)
                os.makedirs(dest_folder, exist_ok=True)
                dest_path = os.path.join(dest_folder, filename_str)
                shutil.copy2(source_path, dest_path)
                atts_html += f"<a class='attachment' href='/jira/secure/attachment/{att_id}/{safe_fname}'>&#128206; {safe_fname}</a> "
            else:
                atts_html += (
                    f"<span style='color:red'>&#10060; {safe_fname} (Missing)</span> "
                )

        cf_html = "".join(
            [
                f"<tr><td><strong>{html.escape(str(cf['name'] or 'Unknown'))}:</strong></td><td>{format_text(cf['value'], project_key_pattern)}</td></tr>"
                for cf in custom_values.get(issue_id, [])
            ]
        )
        com_html = (
            "".join(
                [
                    f"<div class='box'><strong>{html.escape(str(c['author'] or 'Unknown'))}</strong> ({c['created']}):<br>{format_text(c['body'], project_key_pattern)}</div>"
                    for c in comments.get(issue_id, [])
                ]
            )
            or "<em>No comments.</em>"
        )
        wl_html = (
            "".join(
                [
                    f"<div class='box'><strong>{html.escape(str(w['author'] or 'Unknown'))}</strong> logged {w['time']} ({w['created']}):<br>{format_text(w['body'], project_key_pattern)}</div>"
                    for w in worklogs.get(issue_id, [])
                ]
            )
            or "<em>No worklogs.</em>"
        )
        hist_html = (
            "".join(
                [
                    f"<div style='font-size: 0.8em; border-bottom: 1px solid #eee;'><strong>{html.escape(str(h['author'] or 'Unknown'))}</strong> ({h['created']}): Changed <em>{html.escape(str(h['field'] or 'Unknown'))}</em> from [{html.escape(str(h['old'] or 'empty'))}] to [{html.escape(str(h['new'] or 'empty'))}]</div>"
                    for h in history_items.get(issue_id, [])
                ]
            )
            or "<em>No history.</em>"
        )

        page_html = issue_template.format(
            key=key,
            project_key=project_key,
            summary=html.escape(str(issue["summary"] or "")),
            description=format_text(issue["description"], project_key_pattern),
            type=html.escape(str(issue["type"])),
            status=html.escape(str(issue["status"])),
            priority=html.escape(str(issue["priority"])),
            resolution=html.escape(str(issue["resolution"])),
            security=html.escape(str(issue["security"])),
            versions_html=v_html,
            components_html=c_html,
            reporter=html.escape(str(issue["reporter"] or "")),
            assignee=html.escape(str(issue["assignee"] or "")),
            voters=", ".join(str(v) for v in voters.get(issue_id, [])) or "0",
            watchers=", ".join(str(w) for w in watchers.get(issue_id, [])) or "0",
            created=html.escape(str(issue["created"] or "")),
            updated=html.escape(str(issue["updated"] or "")),
            duedate=html.escape(str(issue["duedate"] or "")) or "<em>None</em>",
            timeoriginalestimate=html.escape(str(issue["timeoriginalestimate"] or "")),
            timeestimate=html.escape(str(issue["timeestimate"] or "")),
            timespent=html.escape(str(issue["timespent"] or "")),
            environment_html=env_html,
            subtasks_html=st_html,
            issue_links_html=il_html,
            attachments_html=atts_html or "<em>None</em>",
            custom_fields_html=cf_html,
            comments_html=com_html,
            worklogs_html=wl_html,
            history_html=hist_html,
        )

        issue_dir = os.path.join(BROWSE_DIR, key)
        os.makedirs(issue_dir, exist_ok=True)
        with open(os.path.join(issue_dir, "index.html"), "w", encoding="utf-8") as f:
            f.write(page_html)

    # --- 2. Generate Project Hub Pages ---
    print("Generating Project Hubs...")
    project_hub_template = """<!DOCTYPE html><html><head><meta charset="UTF-8"><title>Project Hub: {name}</title><style>body {{ font-family: sans-serif; margin: 40px auto; max-width: 900px; line-height: 1.6; color: #333; }} .meta {{ background: #f4f5f7; padding: 15px; border-radius: 5px; }} a {{ color: #0052cc; text-decoration: none; }} .rn-link {{ font-size: 0.85em; background: #e3fcef; color: #006644; padding: 2px 8px; border-radius: 12px; margin-left: 10px; border: 1px solid #006644; }}</style></head><body>
        <a href="/jira/index.html">&larr; Master Index</a><h1>Project: {name} ({key})</h1>
        <div class="meta"><strong>Project Lead:</strong> {lead}<br><strong>Description:</strong> {description}</div>
        <h2>Versions & Release Notes</h2><ul>{versions_list_html}</ul>
        <h2>All Issues</h2><ul>{issue_list_html}</ul></body></html>"""

    for p_id, p_data in lookups["projects"].items():
        p_key = p_data.get("key")
        if not p_key:
            continue
        p_dir = os.path.join(BROWSE_DIR, p_key)
        os.makedirs(p_dir, exist_ok=True)

        # Build the All Issues list
        i_list = "".join(
            [
                f"<li><a href='/jira/browse/{i['key']}'>[{i['key']}] {html.escape(str(i['summary'] or ''))}</a> ({html.escape(str(i['status'] or 'Unknown'))})</li>"
                for i in project_issue_lists.get(p_key, [])
            ]
        )

        # Build the Versions & Release Notes list
        p_versions = [
            v_id
            for v_id, v_data in lookups["versions"].items()
            if v_data["project_id"] == p_id
        ]
        v_list = ""
        for v_id in p_versions:
            v_name = html.escape(str(lookups["versions"][v_id]["name"] or "Unknown"))
            # Link directly to the generated file so it works anywhere
            rn_href = f"/jira/secure/ReleaseNote.jspa@projectId={p_id}&styleName=Html&version={v_id}.htm"
            v_list += f"<li><a href='/jira/browse/{p_key}/fixforversion/{v_id}/index.html'>Version {v_name}</a> <a class='rn-link' href='{rn_href}'>View Release Notes</a></li>"

        with open(os.path.join(p_dir, "index.html"), "w", encoding="utf-8") as f:
            f.write(
                project_hub_template.format(
                    name=html.escape(str(p_data["name"] or "Unknown Project")),
                    key=p_key,
                    lead=html.escape(
                        str(
                            lookups["users"].get(p_data["lead"], p_data["lead"])
                            or "Unknown"
                        )
                    ),
                    description=html.escape(str(p_data["description"] or "")),
                    versions_list_html=v_list or "<li><em>No versions found.</em></li>",
                    issue_list_html=i_list or "<li><em>No issues.</em></li>",
                )
            )

    # --- 3. Map Issues to Components and Versions ---
    version_to_issues = defaultdict(list)
    component_to_issues = defaultdict(list)
    for iid, issue in issues.items():
        for vid in fix_versions.get(iid, []):
            version_to_issues[vid].append(issue)
        for cid in issue_components.get(iid, []):
            component_to_issues[cid].append(issue)

    # --- 4. Generate Component Pages ---
    print("Generating Component URLs...")
    for c_id, c_data in lookups["components"].items():
        # Safely extract the project key from the dictionary
        project_key = lookups["projects"].get(c_data["project_id"], {}).get("key")
        if not project_key:
            continue

        comp_dir = os.path.join(BROWSE_DIR, project_key, "component", c_id)
        os.makedirs(comp_dir, exist_ok=True)

        c_issues = component_to_issues.get(c_id, [])
        list_html = (
            "".join(
                [
                    f"<li><a href='/jira/browse/{i['key']}'>[{i['key']}] {html.escape(str(i['summary'] or ''))}</a> ({html.escape(str(i['status'] or 'Unknown'))})</li>"
                    for i in c_issues
                ]
            )
            or "<li><em>No issues in this component.</em></li>"
        )

        with open(os.path.join(comp_dir, "index.html"), "w", encoding="utf-8") as f:
            f.write(
                list_template.format(
                    title=f"Project: {project_key} | Component: {html.escape(str(c_data['name'] or 'Unknown'))}",
                    extra_html="",
                    list_html=list_html,
                )
            )

    # --- 5. Generate Fix Version Pages AND Release Notes ---
    print("Generating Fix Version directories and Release Notes...")
    for v_id, v_data in lookups["versions"].items():
        project_id = v_data["project_id"]
        project_key = lookups["projects"].get(project_id, {}).get("key")
        if not project_key:
            continue

        # 5A. The Standard /fixforversion/ page
        version_dir = os.path.join(BROWSE_DIR, project_key, "fixforversion", v_id)
        os.makedirs(version_dir, exist_ok=True)

        v_issues = version_to_issues.get(v_id, [])
        list_html = (
            "".join(
                [
                    f"<li><a href='/jira/browse/{i['key']}'>[{i['key']}] {html.escape(str(i['summary'] or ''))}</a> ({html.escape(str(i['status'] or 'Unknown'))})</li>"
                    for i in v_issues
                ]
            )
            or "<li><em>No issues.</em></li>"
        )

        # Add the button linking to the Release Notes
        rn_href = f"/jira/secure/ReleaseNote.jspa@projectId={project_id}&styleName=Html&version={v_id}.htm"
        rn_button = f"<a class='rn-btn' href='{rn_href}'>&#128196; View Classic Release Notes</a>"

        with open(os.path.join(version_dir, "index.html"), "w", encoding="utf-8") as f:
            f.write(
                list_template.format(
                    title=f"Project: {project_key} | Fix Version: {html.escape(str(v_data['name'] or 'Unknown'))}",
                    extra_html=rn_button,
                    list_html=list_html,
                )
            )

        # 5B. The Classic Release Notes Page (grouped by Issue Type)
        issues_by_type = defaultdict(list)
        for i in v_issues:
            issues_by_type[i["type"]].append(i)

        rn_content = ""
        for i_type, type_issues in sorted(issues_by_type.items()):
            rn_content += f"<h2>{html.escape(str(i_type or 'Unknown'))}</h2><ul>"
            for i in type_issues:
                rn_content += f"<li><a href='/jira/browse/{i['key']}'>[{i['key']}]</a> - {html.escape(str(i['summary'] or ''))}</li>"
            rn_content += "</ul>"
        if not rn_content:
            rn_content = "<p><em>No issues were found for this release.</em></p>"

        rn_filename = (
            f"ReleaseNote.jspa@projectId={project_id}&styleName=Html&version={v_id}.htm"
        )
        with open(os.path.join(SECURE_DIR, rn_filename), "w", encoding="utf-8") as f:
            f.write(
                release_notes_template.format(
                    project_key=project_key,
                    version_name=html.escape(str(v_data["name"] or "Unknown")),
                    content_html=rn_content,
                )
            )

    print("Generating Master Index...")
    with open(
        os.path.join(OUTPUT_DIR, "jira", "index.html"), "w", encoding="utf-8"
    ) as f:
        f.write(
            "<!DOCTYPE html><html><head><title>Master Index</title></head><body><h1>Jira Master Archive Index</h1><ul>"
        )
        for p_data in lookups["projects"].values():
            if "key" in p_data and p_data["key"]:
                f.write(
                    f"<li><a href='/jira/browse/{p_data['key']}/index.html'><strong>{html.escape(str(p_data['name'] or 'Unknown Project'))} ({p_data['key']})</strong></a></li>"
                )
        f.write("</ul></body></html>")


if __name__ == "__main__":
    setup_directories()
    data = parse_jira_xml(XML_FILE)
    generate_html(*data)
    print(f"Done! 100% Data Extraction complete. Archive is ready in '{OUTPUT_DIR}'.")
