import re
import html


def format_jira_markup(text, project_key_pattern):
    """Convert Jira 3.13 wiki markup to HTML."""
    if not text:
        return ""

    text = str(text).replace("\r\n", "\n").replace("\r", "\n")

    # --- Step 1: Extract protected regions (code/noformat) ---
    placeholders = {}
    _ctr = [0]

    def protect(rendered_html):
        key = f"__PH_{_ctr[0]}__"
        _ctr[0] += 1
        placeholders[key] = rendered_html
        return key

    def replace_code(m):
        lang = (m.group(1) or "").strip()
        lang_attr = f' class="language-{lang}"' if lang else ""
        return protect(f'<pre><code{lang_attr}>{html.escape(m.group(2))}</code></pre>')

    text = re.sub(r'\{code(?::([^}\n]*))?\}(.*?)\{code\}', replace_code, text, flags=re.DOTALL)
    text = re.sub(r'\{noformat\}(.*?)\{noformat\}',
                  lambda m: protect(f'<pre>{html.escape(m.group(1))}</pre>'), text, flags=re.DOTALL)

    # --- Step 2: HTML escape ---
    text = html.escape(text)

    # --- Step 3: Block-level markup (line by line) ---
    lines = text.split("\n")
    out = []
    in_ul = False
    in_ol = False
    in_table = False

    def close_lists():
        nonlocal in_ul, in_ol
        if in_ul:
            out.append("</ul>")
            in_ul = False
        if in_ol:
            out.append("</ol>")
            in_ol = False

    def close_table():
        nonlocal in_table
        if in_table:
            out.append("</table>")
            in_table = False

    for line in lines:
        s = line.strip()

        # Headings: h1. to h6.
        hm = re.match(r'^h([1-6])\.\s+(.*)', s)
        if hm:
            close_lists()
            close_table()
            out.append(f'<h{hm.group(1)}>{hm.group(2)}</h{hm.group(1)}>')
            continue

        # Horizontal rule
        if s == "----":
            close_lists()
            close_table()
            out.append("<hr>")
            continue

        # Table header row: ||col1||col2||
        if s.startswith("||"):
            close_lists()
            if not in_table:
                out.append("<table class='jira-table'>")
                in_table = True
            cells = [c for c in re.split(r"\|\|", s) if c]
            out.append("<tr>" + "".join(f"<th>{c.strip()}</th>" for c in cells) + "</tr>")
            continue

        # Table data row: |cell1|cell2|
        if s.startswith("|") and not s.startswith("||"):
            close_lists()
            if not in_table:
                out.append("<table class='jira-table'>")
                in_table = True
            cells = s.strip("|").split("|")
            out.append("<tr>" + "".join(f"<td>{c.strip()}</td>" for c in cells) + "</tr>")
            continue

        close_table()

        # Unordered list: * item (supports ** for nesting, rendered flat)
        ulm = re.match(r'^(\*+)\s+(.*)', s)
        if ulm:
            if in_ol:
                out.append("</ol>")
                in_ol = False
            if not in_ul:
                out.append("<ul>")
                in_ul = True
            out.append(f"<li>{ulm.group(2)}</li>")
            continue

        # Ordered list: # item
        olm = re.match(r'^(#+)\s+(.*)', s)
        if olm:
            if in_ul:
                out.append("</ul>")
                in_ul = False
            if not in_ol:
                out.append("<ol>")
                in_ol = True
            out.append(f"<li>{olm.group(2)}</li>")
            continue

        # Empty line closes lists
        if s == "":
            close_lists()
            out.append("")
            continue

        close_lists()
        out.append(line)

    close_lists()
    close_table()
    text = "\n".join(out)

    # --- Step 4: Block quote / panel ---
    text = re.sub(r'\{quote\}(.*?)\{quote\}',
                  r'<blockquote>\1</blockquote>', text, flags=re.DOTALL)

    def repl_panel(m):
        params = m.group(1) or ""
        content = m.group(2)
        tm = re.search(r'title=([^|}]+)', params)
        title_html = (f'<div class="panel-title">{tm.group(1).strip()}</div>' if tm else "")
        return f'<div class="panel">{title_html}{content}</div>'

    text = re.sub(r'\{panel(?::([^}]*))?\}(.*?)\{panel\}', repl_panel, text, flags=re.DOTALL)

    # --- Step 5: Inline markup ---
    # {color:X}text{color}
    text = re.sub(r'\{color:([^}]+)\}(.*?)\{color\}',
                  lambda m: f'<span style="color:{m.group(1)}">{m.group(2)}</span>',
                  text, flags=re.DOTALL)

    # {{monospace}}
    text = re.sub(r'\{\{(.*?)\}\}', r'<code>\1</code>', text)

    # [text|url] / [url] / [~user]
    def repl_link(m):
        inner = m.group(1)
        if "|" in inner:
            label, url = inner.split("|", 1)
            url = url.strip()
            if re.match(r'javascript:', url, re.I):
                return html.escape(label.strip())
            return f'<a href="{url}">{label.strip()}</a>'
        elif inner.startswith("~"):
            return f'<span class="mention">@{inner[1:]}</span>'
        else:
            url = inner.strip()
            if re.match(r'https?://|ftp://', url, re.I):
                return f'<a href="{url}">{url}</a>'
            return m.group(0)

    text = re.sub(r'\[([^\]\n]+)\]', repl_link, text)

    # Bold *text*
    text = re.sub(r'(?<!\w)\*(\S(?:[^*\n]*\S)?)\*(?!\w)', r'<strong>\1</strong>', text)
    # Italic _text_
    text = re.sub(r'(?<![_\w])_(\S(?:[^_\n]*\S)?)_(?![_\w])', r'<em>\1</em>', text)
    # Underline +text+
    text = re.sub(r'(?<!\w)\+(\S(?:[^+\n]*\S)?)\+(?!\w)', r'<u>\1</u>', text)
    # Strikethrough -text-
    text = re.sub(r'(?<!\w)-(\S(?:[^-\n]*\S)?)-(?!\w)', r'<del>\1</del>', text)
    # Superscript ^text^
    text = re.sub(r'(?<!\w)\^(\S(?:[^^\n]*\S)?)\^(?!\w)', r'<sup>\1</sup>', text)
    # Subscript ~text~
    text = re.sub(r'(?<!\w)~(\S(?:[^~\n]*\S)?)~(?!\w)', r'<sub>\1</sub>', text)
    # Citation ??text??
    text = re.sub(r'\?\?(\S(?:[^?\n]*\S)?)\?\?', r'<cite>\1</cite>', text)

    # --- Step 6: Project key auto-linking (skip inside HTML tags) ---
    if project_key_pattern:
        parts = re.split(r'(<[^>]+>)', text)
        in_anchor = False
        result = []
        for part in parts:
            if part.startswith("<"):
                if re.match(r'<a[\s>]', part, re.I):
                    in_anchor = True
                elif re.match(r'</a>', part, re.I):
                    in_anchor = False
                result.append(part)
            else:
                if not in_anchor:
                    part = project_key_pattern.sub(
                        r'<a href="/jira/browse/\1">\1</a>', part
                    )
                result.append(part)
        text = "".join(result)

    # --- Step 7: Newlines to <br> (skip block-level element lines) ---
    _BLOCK_LINE = re.compile(
        r'^\s*</?(?:ul|ol|li|h[1-6]|blockquote|div|table|tr|th|td|pre|hr)[\s>]',
        re.I,
    )
    text = "".join(
        line if _BLOCK_LINE.match(line) else line + "<br>"
        for line in text.split("\n")
    )

    # --- Step 8: Restore protected blocks ---
    for key, value in placeholders.items():
        text = text.replace(key, value)

    return text
