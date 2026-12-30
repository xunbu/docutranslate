# SPDX-License-Identifier: MPL-2.0
"""Pair Markdown paragraphs after translation, independently of the request size."""
import re
from html.parser import HTMLParser

from docutranslate.utils.markdown_splitter import MarkdownBlockSplitter, join_markdown_with_layout


# Blank lines inside fenced code, display math or a table are not paragraph breaks.
_BOUNDARY = re.compile(
    # Prefer complete, line-delimited fences over the splitter's inline
    # triple markers. A literal ``` inside a longer Markdown example is data.
    r"(?m:^ {0,3}(?P<ticks>`{3,})(?!`)[^`\r\n]*\r?\n[\s\S]*?^ {0,3}(?P=ticks)`*[ \t]*(?=\r?$))"
    r"|(?m:^ {0,3}(?P<tildes>~{3,})(?!~)[^\r\n]*\r?\n[\s\S]*?^ {0,3}(?P=tildes)~*[ \t]*(?=\r?$))"
    + "|" + MarkdownBlockSplitter().special_token_pattern
    + r"|<table\b[^>]*>[\s\S]*?</table>|(?P<gap>\r?\n(?:[ \t]*\r?\n)+)",
    re.IGNORECASE,
)


class _TableDepth(HTMLParser):
    depth = 0

    def handle_starttag(self, tag, attrs):
        if tag == "table":
            self.depth += 1

    def handle_endtag(self, tag):
        if tag == "table" and self.depth:
            self.depth -= 1


def _paragraph_gaps(text: str):
    # An apparent </table> can end an inner table or occur inside a comment.
    # Do not feed fenced examples or math to the HTML parser.
    table = None
    end = 0
    for token in _BOUNDARY.finditer(text):
        if table is not None:
            table.feed(text[end:token.start()])
            if not table.depth:
                table = None
        if token[0][:6].lower() == "<table":
            table = table or _TableDepth()
            table.feed(token[0])
        if token["gap"] and not (table and table.depth):
            yield token
        end = token.end()


def _paragraphs(text: str) -> tuple[list[str], list[str]]:
    paragraphs, gaps = [], []
    start = 0
    for match in _paragraph_gaps(text):
        paragraphs.append(text[start:match.start()])
        gaps.append(match["gap"])
        start = match.end()
    paragraphs.append(text[start:])
    return paragraphs, gaps


def _pair(source: str, translation: str, mode: str, gap: str) -> str:
    if not translation.strip() or source.strip() == translation.strip():
        return source
    translation = translation.replace(r'\（', r'\(').replace(r'\）', r'\)')
    if mode == "prepend":
        return translation + gap + source
    return source + gap + translation


def _group_ends(chunks: list[str], separators: list[str]):
    # A request can end at a blank line *inside* an HTML table. Verify each
    # candidate against the whole input so even tags split across requests work.
    offsets = {}
    position = 0
    for index, (chunk, sep) in enumerate(zip(chunks, separators[1:-1]), 1):
        position += len(chunk)
        if sep.count("\n") >= 2:
            offsets[position + len(sep) - len(sep.lstrip(" \t"))] = index
        position += len(sep)
    if offsets:
        raw = "".join(chunk + sep for chunk, sep in zip(chunks, separators[1:]))
        for match in _paragraph_gaps(raw):
            if match.start() in offsets:
                yield offsets[match.start()]
    if chunks:
        yield len(chunks)


def join_bilingual_markdown(chunks: list[str], translations: list[str],
                            separators: list[str], mode: str) -> str:
    """Reuse the request boundaries only where they also separate paragraphs."""
    gap = "\r\n\r\n" if any("\r\n" in s for s in separators + chunks) else "\n\n"
    output = [separators[0]]
    start = 0
    for end in _group_ends(chunks, separators):
        # Stitch split lines and code fences before pairing. The outer separators
        # belong to the document and should appear exactly once.
        between = separators[start + 1:end]
        source = join_markdown_with_layout(chunks[start:end], between)
        target = join_markdown_with_layout(translations[start:end], between)
        originals, gaps = _paragraphs(source)
        translated, _ = _paragraphs(target)
        if len(originals) != len(translated):
            # The model merged or split paragraphs. Keep both complete blocks
            # rather than guessing which paragraphs correspond or truncating one.
            output.append(_pair(source, target, mode, gap))
        else:
            for index, (original, result) in enumerate(zip(originals, translated)):
                if index:
                    output.append(gaps[index - 1])
                output.append(_pair(original, result, mode, gap))
        output.append(separators[end])
        start = end
    return "".join(output)
