import html
import os
import re
import shutil
import xml.etree.ElementTree as ET
from collections import defaultdict

from jinja2 import Environment, FileSystemLoader

from .config import (
    ATTACH_DIR,
    ATTACHMENTS_RAW_DIR,
    BROWSE_DIR,
    OUTPUT_DIR,
    SECURE_DIR,
    TEMPLATES_DIR,
)
from .markup import format_jira_markup

env = Environment(loader=FileSystemLoader(TEMPLATES_DIR), autoescape=False)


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
    issue_filter=None,
):
    if issue_filter:
        print(f"Regenerating HTML for issue {issue_filter}...")
    else:
        print("Generating Complete HTML Archive...")

    project_keys = [p["key"] for p in lookups["projects"].values() if p.get("key")]

    if project_keys:
        project_key_pattern = re.compile(
            rf"\b((?:{'|'.join(re.escape(k) for k in project_keys)})-\d+)\b"
        )
    else:
        project_key_pattern = None

    # --- 1. Generate Issues ---
    parent_of = {
        child_id: parent_id
        for parent_id, child_ids in subtasks.items()
        for child_id in child_ids
    }

    project_issue_lists = defaultdict(list)
    for issue_id, issue in issues.items():
        key = issue.get("key")
        if not key:
            continue
        if issue_filter and key != issue_filter:
            continue

        project_key = key.split("-")[0]
        project_issue_lists[project_key].append(issue)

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
            f"<div class='box'><strong>Environment:</strong><br>{format_jira_markup(issue['environment'], project_key_pattern)}</div>"
            if issue["environment"]
            else ""
        )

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

        atts_html = ""
        for a in attachments.get(issue_id, []):
            filename_str = str(a["filename"] or "unknown")
            safe_fname = html.escape(filename_str)
            att_id = a["id"]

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
                f"<tr><td><strong>{html.escape(str(cf['name'] or 'Unknown'))}:</strong></td><td>{format_jira_markup(cf['value'], project_key_pattern)}</td></tr>"
                for cf in custom_values.get(issue_id, [])
            ]
        )
        com_html = (
            "".join(
                [
                    f"<div class='box'><strong>{html.escape(str(c['author'] or 'Unknown'))}</strong> ({c['created']}):<br>{format_jira_markup(c['body'], project_key_pattern)}</div>"
                    for c in comments.get(issue_id, [])
                ]
            )
            or "<em>No comments.</em>"
        )
        wl_html = (
            "".join(
                [
                    f"<div class='box'><strong>{html.escape(str(w['author'] or 'Unknown'))}</strong> logged {w['time']} ({w['created']}):<br>{format_jira_markup(w['body'], project_key_pattern)}</div>"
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

        parent_id = parent_of.get(issue_id)
        parent_html = ""
        if parent_id and parent_id in issues:
            p_issue = issues[parent_id]
            p_key = p_issue.get("key", "")
            p_summary = html.escape(str(p_issue.get("summary", "") or ""))
            parent_html = f"<a href='/jira/browse/{p_key}'>[{p_key}] {p_summary}</a>"

        page_html = env.get_template("issue.jinja2").render(
            key=key,
            project_key=project_key,
            summary=html.escape(str(issue["summary"] or "")),
            description=format_jira_markup(issue["description"], project_key_pattern),
            type=html.escape(str(issue["type"])),
            status=html.escape(str(issue["status"])),
            priority=html.escape(str(issue["priority"])),
            resolution=html.escape(str(issue["resolution"])),
            security=html.escape(str(issue["security"])),
            versions_html=v_html,
            components_html=c_html,
            reporter=html.escape(str(issue["reporter"] or "")),
            assignee=html.escape(str(issue["assignee"] or "")),
            voters=", ".join(html.escape(str(v)) for v in voters.get(issue_id, [])) or "0",
            watchers=", ".join(html.escape(str(w)) for w in watchers.get(issue_id, [])) or "0",
            created=html.escape(str(issue["created"] or "")),
            updated=html.escape(str(issue["updated"] or "")),
            duedate=html.escape(str(issue["duedate"] or "")) or "<em>None</em>",
            timeoriginalestimate=html.escape(str(issue["timeoriginalestimate"] or "")),
            timeestimate=html.escape(str(issue["timeestimate"] or "")),
            timespent=html.escape(str(issue["timespent"] or "")),
            parent_html=parent_html,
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

    if issue_filter:
        return

    # --- 2. Generate Project Hub Pages ---
    print("Generating Project Hubs...")

    for p_id, p_data in lookups["projects"].items():
        p_key = p_data.get("key")
        if not p_key:
            continue
        p_dir = os.path.join(BROWSE_DIR, p_key)
        os.makedirs(p_dir, exist_ok=True)

        i_list = "".join(
            [
                f"<li><a href='/jira/browse/{i['key']}'>[{i['key']}] {html.escape(str(i['summary'] or ''))}</a> ({html.escape(str(i['status'] or 'Unknown'))})</li>"
                for i in sorted(project_issue_lists.get(p_key, []), key=lambda i: int(i["key"].split("-")[1]))
            ]
        )

        p_versions = [
            v_id
            for v_id, v_data in lookups["versions"].items()
            if v_data["project_id"] == p_id
        ]
        v_list = ""
        for v_id in p_versions:
            v_name = html.escape(str(lookups["versions"][v_id]["name"] or "Unknown"))
            rn_href = f"/jira/secure/ReleaseNote.jspa@projectId={p_id}&amp;styleName=Html&amp;version={v_id}.htm"
            v_list += f"<li><a href='/jira/browse/{p_key}/fixforversion/{v_id}/index.html'>Version {v_name}</a> <a class='rn-link' href='{rn_href}'>View Release Notes</a></li>"

        with open(os.path.join(p_dir, "index.html"), "w", encoding="utf-8") as f:
            f.write(
                env.get_template("project_hub.jinja2").render(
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
        project_key = lookups["projects"].get(c_data["project_id"], {}).get("key")
        if not project_key:
            continue

        comp_dir = os.path.join(BROWSE_DIR, project_key, "component", c_id)
        os.makedirs(comp_dir, exist_ok=True)

        with open(os.path.join(comp_dir, "index.html"), "w", encoding="utf-8") as f:
            f.write(
                env.get_template("component.jinja2").render(
                    title=f"Project: {project_key} | Component: {html.escape(str(c_data['name'] or 'Unknown'))}",
                    project_key=project_key,
                    issues=component_to_issues.get(c_id, []),
                )
            )

    # --- 5. Generate Fix Version Pages AND Release Notes ---
    print("Generating Fix Version directories and Release Notes...")
    for v_id, v_data in lookups["versions"].items():
        project_id = v_data["project_id"]
        project_key = lookups["projects"].get(project_id, {}).get("key")
        if not project_key:
            continue

        version_dir = os.path.join(BROWSE_DIR, project_key, "fixforversion", v_id)
        os.makedirs(version_dir, exist_ok=True)

        v_issues = version_to_issues.get(v_id, [])
        rn_href = f"/jira/secure/ReleaseNote.jspa@projectId={project_id}&amp;styleName=Html&amp;version={v_id}.htm"

        with open(os.path.join(version_dir, "index.html"), "w", encoding="utf-8") as f:
            f.write(
                env.get_template("fix_version.jinja2").render(
                    title=f"Project: {project_key} | Fix Version: {html.escape(str(v_data['name'] or 'Unknown'))}",
                    project_key=project_key,
                    rn_href=rn_href,
                    issues=v_issues,
                )
            )

        rn_filename = (
            f"ReleaseNote.jspa@projectId={project_id}&styleName=Html&version={v_id}.htm"
        )
        with open(os.path.join(SECURE_DIR, rn_filename), "w", encoding="utf-8") as f:
            f.write(
                env.get_template("release_notes.jinja2").render(
                    project_key=project_key,
                    version_name=html.escape(str(v_data["name"] or "Unknown")),
                    issues=v_issues,
                )
            )

    print("Generating Master Index...")
    _write_master_index(lookups["projects"].values())


def _write_master_index(projects):
    os.makedirs(os.path.join(OUTPUT_DIR, "jira"), exist_ok=True)
    sorted_projects = sorted(
        (p for p in projects if p.get("key")),
        key=lambda p: (p.get("name") or "").lower(),
    )
    content = env.get_template("master_index.jinja2").render(projects=sorted_projects)
    with open(os.path.join(OUTPUT_DIR, "jira", "index.html"), "w", encoding="utf-8") as f:
        f.write(content)


def generate_master_index(xml_path):
    projects = []

    # Track parent map to enable proper element removal
    parent_map = {}
    context = ET.iterparse(xml_path, events=("start", "end"))

    for event, elem in context:
        if event == "start":
            # Track parent-child relationships
            for child in elem:
                parent_map[child] = elem
        elif event == "end":
            if elem.tag == "Project":
                proj_key = elem.get("key") or elem.get("pkey")
                if proj_key:
                    projects.append({
                        "key": proj_key,
                        "name": elem.get("name"),
                    })

            # Clear element and remove from parent to free memory
            elem.clear()
            if elem in parent_map:
                parent = parent_map[elem]
                parent.remove(elem)
                del parent_map[elem]

    _write_master_index(projects)
    print("Master index regenerated.")
