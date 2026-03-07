import re

import pytest

from jira_parser.markup import format_jira_markup

# Convenience: call without project-key auto-linking
def markup(text):
    return format_jira_markup(text, None)


class TestEdgeCases:
    def test_none_returns_empty(self):
        assert format_jira_markup(None, None) == ""

    def test_empty_string_returns_empty(self):
        assert format_jira_markup("", None) == ""

    def test_plain_text_gets_br(self):
        result = markup("hello world")
        assert "hello world" in result
        assert result.endswith("<br>")

    def test_html_special_chars_escaped(self):
        result = markup("<script>alert('xss')</script>")
        assert "<script>" not in result
        assert "&lt;script&gt;" in result

    def test_ampersand_escaped(self):
        result = markup("a & b")
        assert "a &amp; b" in result


class TestHeadings:
    @pytest.mark.parametrize("level", range(1, 7))
    def test_heading_levels(self, level):
        result = markup(f"h{level}. My Title")
        assert f"<h{level}>My Title</h{level}>" in result

    def test_heading_no_trailing_br(self):
        result = markup("h1. Title")
        assert result == "<h1>Title</h1>"

    def test_heading_content_preserved(self):
        result = markup("h2. Hello World")
        assert "<h2>Hello World</h2>" in result


class TestHorizontalRule:
    def test_four_dashes_becomes_hr(self):
        result = markup("----")
        assert "<hr>" in result

    def test_hr_no_trailing_br(self):
        result = markup("----")
        assert result == "<hr>"


class TestUnorderedList:
    def test_single_item(self):
        result = markup("* item one")
        assert "<ul>" in result
        assert "<li>item one</li>" in result
        assert "</ul>" in result

    def test_multiple_items(self):
        result = markup("* alpha\n* beta\n* gamma")
        assert result.count("<li>") == 3
        assert "<li>alpha</li>" in result
        assert "<li>beta</li>" in result
        assert "<li>gamma</li>" in result

    def test_nested_star_renders_flat(self):
        result = markup("** nested")
        assert "<li>nested</li>" in result

    def test_list_closed_on_empty_line(self):
        result = markup("* item\n\nsome text")
        assert "</ul>" in result


class TestOrderedList:
    def test_single_item(self):
        result = markup("# step one")
        assert "<ol>" in result
        assert "<li>step one</li>" in result
        assert "</ol>" in result

    def test_multiple_items(self):
        result = markup("# first\n# second")
        assert result.count("<li>") == 2

    def test_list_closed_after(self):
        result = markup("# item\n\ntext")
        assert "</ol>" in result


class TestTables:
    def test_header_row(self):
        result = markup("||Name||Value||")
        assert "<table class='jira-table'>" in result
        assert "<th>Name</th>" in result
        assert "<th>Value</th>" in result
        assert "</table>" in result

    def test_data_row(self):
        result = markup("|foo|bar|")
        assert "<td>foo</td>" in result
        assert "<td>bar</td>" in result

    def test_mixed_header_and_data(self):
        result = markup("||Col1||Col2||\n|a|b|")
        assert "<th>Col1</th>" in result
        assert "<td>a</td>" in result

    def test_table_no_trailing_br(self):
        result = markup("||H||")
        assert not result.endswith("<br>")


class TestCodeBlocks:
    def test_code_block_wraps_in_pre_code(self):
        result = markup("{code}print('hello'){code}")
        assert "<pre><code>" in result
        assert "</code></pre>" in result
        assert "print" in result

    def test_code_block_with_language(self):
        result = markup("{code:python}x = 1{code}")
        assert 'class="language-python"' in result

    def test_code_block_escapes_html(self):
        result = markup("{code}<script>evil</script>{code}")
        assert "<script>" not in result
        assert "&lt;script&gt;" in result

    def test_noformat_block(self):
        result = markup("{noformat}raw text{noformat}")
        assert "<pre>raw text</pre>" in result

    def test_code_content_not_double_escaped(self):
        result = markup("{code}a & b{code}")
        assert "&amp;amp;" not in result
        assert "&amp;" in result


class TestInlineMarkup:
    def test_bold(self):
        result = markup("*bold text*")
        assert "<strong>bold text</strong>" in result

    def test_italic(self):
        result = markup("_italic text_")
        assert "<em>italic text</em>" in result

    def test_underline(self):
        result = markup("+underlined+")
        assert "<u>underlined</u>" in result

    def test_strikethrough(self):
        result = markup("-struck-")
        assert "<del>struck</del>" in result

    def test_superscript(self):
        result = markup("^super^")
        assert "<sup>super</sup>" in result

    def test_subscript(self):
        result = markup("~sub~")
        assert "<sub>sub</sub>" in result

    def test_citation(self):
        result = markup("??cited text??")
        assert "<cite>cited text</cite>" in result

    def test_monospace(self):
        result = markup("{{monospace}}")
        assert "<code>monospace</code>" in result

    def test_color(self):
        result = markup("{color:red}red text{color}")
        assert 'style="color:red"' in result
        assert "red text" in result


class TestLinks:
    def test_labeled_link(self):
        result = markup("[Click here|https://example.com]")
        assert '<a href="https://example.com">Click here</a>' in result

    def test_bare_url(self):
        result = markup("[https://example.com]")
        assert '<a href="https://example.com">' in result

    def test_mention(self):
        result = markup("[~jdoe]")
        assert '<span class="mention">@jdoe</span>' in result

    def test_javascript_link_stripped(self):
        result = markup("[Click|javascript:alert(1)]")
        assert "javascript:" not in result
        assert "<a" not in result

    def test_bare_non_url_not_linked(self):
        result = markup("[not a url]")
        assert "[not a url]" in result
        assert "<a" not in result


class TestBlockQuoteAndPanel:
    def test_quote_block(self):
        result = markup("{quote}quoted text{quote}")
        assert "<blockquote>" in result
        assert "quoted text" in result
        assert "</blockquote>" in result

    def test_panel_without_title(self):
        result = markup("{panel}content{panel}")
        assert '<div class="panel">' in result
        assert "content" in result

    def test_panel_with_title(self):
        result = markup("{panel:title=My Panel}content{panel}")
        assert '<div class="panel-title">My Panel</div>' in result
        assert "content" in result


class TestProjectKeyAutoLinking:
    def test_issue_key_becomes_link(self):
        pattern = re.compile(r"\b((?:TEST|PROJ)-\d+)\b")
        result = format_jira_markup("See TEST-123 for details", pattern)
        assert '<a href="/jira/browse/TEST-123">TEST-123</a>' in result

    def test_key_inside_existing_link_not_double_linked(self):
        pattern = re.compile(r"\b((?:TEST)-\d+)\b")
        result = format_jira_markup("[TEST-1|https://example.com]", pattern)
        # The link text after markup processing should not be double-wrapped
        assert result.count("<a") == 1

    def test_no_pattern_leaves_text_unchanged(self):
        result = format_jira_markup("TEST-123", None)
        assert "<a" not in result
        assert "TEST-123" in result

    def test_multiple_keys_all_linked(self):
        pattern = re.compile(r"\b((?:TEST|PROJ)-\d+)\b")
        result = format_jira_markup("TEST-1 and PROJ-2", pattern)
        assert '<a href="/jira/browse/TEST-1">TEST-1</a>' in result
        assert '<a href="/jira/browse/PROJ-2">PROJ-2</a>' in result
