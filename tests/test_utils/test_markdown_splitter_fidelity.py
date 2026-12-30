"""Fidelity regressions for the layout-aware Markdown splitter.

``join_markdown_with_layout(*split_markdown_with_layout(text))`` must reproduce
``text`` exactly. The old implementation dropped the indentation before the first
block, dropped trailing whitespace/CRLF, and inserted a blank line at every seam
of an oversized fenced code block.
"""
import random

import pytest

from docutranslate.utils.markdown_splitter import (
    MERGE_CODE_TOKEN,
    join_markdown_with_layout,
    split_markdown_with_layout,
)

GIANT_FENCE = "```python\n" + "\n".join(f"line_{i} = {i}  # padding" for i in range(200)) + "\n```\n"

SAMPLES = {
    "empty": "",
    "whitespace only": "\n\n   \n",
    "simple": "# Title\n\nbody\n",
    "no trailing newline": "# Title\n\nbody",
    "indented first block": "    code line\n\nnormal\n",
    "crlf": "a\r\n\r\nb\r\n",
    "leading blank lines": "\n\n\n# H\n\ntext\n",
    "trailing blank lines": "# H\n\ntext\n\n\n\n",
    "tabs": "\tindented\n\tmore\n\nplain\n",
    "nested list": "- a\n  - b\n    - c\n\npara\n",
    "inline code": "Run `echo $$` to get the pid.\n\nnext\n",
    "display math": "before\n\n$$\nx=1\n$$\n\nafter\n",
    "placeholder": "![img](a.png)\n\ntext\n",
    "table": "| a | b |\n|---|---|\n| 1 | 2 |\n\ntext\n",
    "pep8 fence": "```python\ndef a():\n    pass\n\n\ndef b():\n    pass\n```\n",
    "fence with crlf": "```sh\r\necho hi\r\n```\r\n\r\nnext\r\n",
    "two fences": "```a\n1\n```\n\nmid\n\n```b\n2\n```\n",
    "giant fence": GIANT_FENCE,
    "giant fence + text": "intro para\n\n" + GIANT_FENCE + "\ntail para\n",
    "giant plain text": ("word " * 600) + "\n\nend\n",
    "unicode crlf": "# Ünïcode\n\n中文\r\n\r\nmore\r\n",
}

LIMITS = [10, 50, 200, 3000]


@pytest.mark.parametrize("limit", LIMITS)
def test_round_trip_is_lossless(limit):
    for name, text in SAMPLES.items():
        chunks, separators = split_markdown_with_layout(text, max_block_size=limit)
        rebuilt = join_markdown_with_layout(chunks, separators)
        assert rebuilt == text, f"{name!r} changed at max_block_size={limit}"


def test_separator_contract_length():
    chunks, separators = split_markdown_with_layout("# A\n\ntext\n\n## B\n", max_block_size=8)
    assert len(separators) == len(chunks) + 1


def test_legacy_separator_list_is_still_accepted():
    chunks, separators = split_markdown_with_layout("a\n\nb\n", max_block_size=3000)
    assert join_markdown_with_layout(chunks, separators[1:-1]) == "a\n\nb"


def test_whitespace_only_input_survives():
    chunks, separators = split_markdown_with_layout("\n\n   \n")
    assert chunks == []
    assert join_markdown_with_layout(chunks, separators) == "\n\n   \n"


def test_oversized_code_block_has_no_spurious_blank_line():
    text = "```python\n" + "\n".join(f"line_{i} = {i}" for i in range(200)) + "\n```\n"
    chunks, separators = split_markdown_with_layout(text, max_block_size=200)

    assert chunks, "the oversized fence must be split"
    assert all("\n\n" not in chunk for chunk in chunks), chunks[:3]
    assert separators.count(MERGE_CODE_TOKEN) == len(chunks) - 1
    assert join_markdown_with_layout(chunks, separators) == text


@pytest.mark.parametrize("table", [
    "| City | Count |\n| :--- | ---: |\n| 北京 | 12 |\n| A \\| B | 3 |",
    "City | Count\r\n:--- | ---:\r\n北京 | 12\r\nShanghai | 8",
    "| Column |\n| --- |\n| <ph-ABC> |",
    '<TABLE class="grid">\n<tr><td>北京</td><td><ph-1></td></tr>\n</TABLE>',
    "<table><tr><td>" + "word " * 60 + "</td></tr></table>",
])
def test_table_is_atomic_even_over_budget(table):
    text = "intro\r\n\r\n" + table + "\r\n\r\nend\n"
    chunks, separators = split_markdown_with_layout(text, max_block_size=16)

    assert chunks == ["intro", table, "end"]
    assert join_markdown_with_layout(chunks, separators) == text


def test_table_moves_to_next_chunk_when_it_does_not_fit():
    table = "| A | B |\n|---|---|\n| 1 | 2 |"
    text = "intro paragraph\n" + table + "\ntail"
    chunks, separators = split_markdown_with_layout(text, max_block_size=len(table))

    assert chunks == ["intro paragraph", table, "tail"]
    assert join_markdown_with_layout(chunks, separators) == text


def test_non_tables_are_still_split():
    for text in [
        "one | two\nthree | four\nfive | six",
        "a | b\n----\nordinary text",
        "<table>unfinished\n" + "word " * 20,
    ]:
        chunks, separators = split_markdown_with_layout(text, max_block_size=12)
        assert all(len(chunk.encode()) <= 12 for chunk in chunks)
        assert join_markdown_with_layout(chunks, separators) == text


def test_adjacent_html_tables_do_not_swallow_surrounding_blocks():
    table = "<table><tr><td>$$x + y$$</td></tr></table>"
    text = table + "\n\n<ph-X>\n\n" + table
    chunks, separators = split_markdown_with_layout(text, max_block_size=12)

    assert chunks == [table, "<ph-X>", table]
    assert join_markdown_with_layout(chunks, separators) == text


def test_table_example_in_fenced_code_uses_code_splitting():
    text = "```md\n| A | B |\n|---|---|\n| 1 | 2 |\n| 3 | 4 |\n```"
    chunks, separators = split_markdown_with_layout(text, max_block_size=24)

    assert MERGE_CODE_TOKEN in separators
    assert join_markdown_with_layout(chunks, separators) == text


def test_seeded_fuzz_round_trip():
    rng = random.Random(20261005)
    alphabet = ["a", "b", " ", "\n", "\t", "#", "`", "$", "*", "-", "中", "\r", "|", "(", ")"]
    for _ in range(300):
        text = "".join(rng.choice(alphabet) for _ in range(rng.randint(0, 120)))
        limit = rng.choice([5, 16, 64, 256])
        chunks, separators = split_markdown_with_layout(text, max_block_size=limit)
        assert join_markdown_with_layout(chunks, separators) == text, (text, limit)

@pytest.mark.parametrize("table", [
    "<table><tr><td><TABLE><tr><td>inside</td></tr></TABLE></td><td>tail</td></tr></table>",
    '<table title="</table>"><tr><td>quoted</td></tr></table>',
    "<table><tr><td><!-- </table> -->after comment</td></tr></table>",
    "<table><tr><td><script>const marker = '</table>';</script>text</td></tr></table>",
])
def test_html_table_ends_only_at_the_outer_closing_tag(table):
    after = "<table><tr><td>second</td></tr></table>"
    source = "before\r\n\r\n" + table + "\r\n\r\n" + after + "\n\nafter"
    chunks, separators = split_markdown_with_layout(source, max_block_size=16)
    assert chunks == ["before", table, after, "after"]
    assert join_markdown_with_layout(chunks, separators) == source


def test_unclosed_outer_table_does_not_swallow_the_rest_of_the_document():
    source = "<table><tr><td><table>inner</table>\n\n" + "more text " * 30
    chunks, separators = split_markdown_with_layout(source, max_block_size=16)
    assert len(chunks) > 10
    assert join_markdown_with_layout(chunks, separators) == source
