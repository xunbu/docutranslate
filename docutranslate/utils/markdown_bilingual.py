# SPDX-License-Identifier: MPL-2.0
"""Pair Markdown paragraphs after translation, independently of the request size."""
import re

from docutranslate.utils.markdown_splitter import MarkdownBlockSplitter, join_markdown_with_layout


# Blank lines inside fenced code, display math or a table are not paragraph breaks.
_BOUNDARY = re.compile(
    MarkdownBlockSplitter().special_token_pattern
    + r"|<table\b[^>]*>[\s\S]*?</table>|(?P<gap>\r?\n(?:[ \t]*\r?\n)+)",
    re.IGNORECASE,
)


def _paragraphs(text: str) -> tuple[list[str], list[str]]:
    paragraphs, gaps = [], []
    start = 0
    for match in _BOUNDARY.finditer(text):
        if match["gap"]:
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
        for match in _BOUNDARY.finditer(raw):
            if match["gap"] and match.start() in offsets:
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
