# SPDX-License-Identifier: MPL-2.0
import asyncio

import pytest

from docutranslate.core.factory import create_workflow_from_payload
from docutranslate.core.schemas import MarkdownWorkflowParams
from docutranslate.ir.markdown_document import MarkdownDocument
from docutranslate.translator.ai_translator.md_translator import MDTranslator, MDTranslatorConfig
from docutranslate.utils.markdown_bilingual import join_bilingual_markdown


class LocalAgent:
    def __init__(self, translate):
        self.translate = translate
        self.requests = []

    def send_chunks(self, chunks):
        self.requests.extend(chunks)
        return [self.translate(chunk) for chunk in chunks]

    async def send_chunks_async(self, chunks):
        return self.send_chunks(chunks)


def render(source, mode, *, size=5000, translate=None, use_async=False):
    config = MDTranslatorConfig(skip_translate=True, chunk_size=size, insert_mode=mode)
    translator = MDTranslator(config)
    agent = LocalAgent(translate or (lambda text: text.replace("Alpha", "甲").replace("Beta", "乙")))
    translator.translate_agent = agent
    document = MarkdownDocument(suffix=".md", content=source.encode())
    if use_async:
        asyncio.run(translator.translate_async(document))
    else:
        translator.translate(document)
    return document.content.decode(), agent.requests


@pytest.mark.parametrize("use_async", [True, False])
def test_pair_paragraphs_without_changing_requests(use_async):
    source = "\nAlpha\ncontinues\n \nBeta\n\n"
    plain, requests = render(source, "replace", use_async=use_async)
    assert plain == "\n甲\ncontinues\n \n乙\n\n"
    assert requests == [source.strip()]
    for mode, expected in [
        ("append", "\nAlpha\ncontinues\n\n甲\ncontinues\n \nBeta\n\n乙\n\n"),
        ("prepend", "\n甲\ncontinues\n\nAlpha\ncontinues\n \n乙\n\nBeta\n\n"),
    ]:
        output, chunks = render(source, mode, use_async=use_async)
        assert output == expected
        assert chunks == requests


def test_keep_untranslated_blocks_and_image_once():
    source = "Alpha\n\n![](https://example.org/photo.png)\n\n$$x\n\ny$$\n\nBeta"
    result, chunks = render(source, "append")
    assert result == source.replace("Alpha", "Alpha\n\n甲").replace("Beta", "Beta\n\n乙")
    assert "photo.png" not in "".join(chunks)


@pytest.mark.parametrize("wrapper", ["~~~md\n{}\n~~~", "$$\n{}\n$$", "<table><tr><td>{}</td></tr></table>"])
def test_do_not_interleave_inside_protected_blocks(wrapper):
    source = wrapper.format("Alpha\n\nBeta")
    assert render(source, "append")[0] == source + "\n\n" + wrapper.format("甲\n\n乙")


def test_table_across_a_request_boundary():
    chunks = ["<table><tr><td>Alpha", "Beta</td></tr></table>"]
    translated = ["<table><tr><td>甲", "乙</td></tr></table>"]
    result = join_bilingual_markdown(chunks, translated, ["", "\n\n", ""], "append")
    assert result == "\n\n".join(chunks + translated)


def test_fence_across_a_request_boundary():
    wrapper = "~~~md\n{}\n~~~"
    text = "Alpha is a long string\n\nBeta is a long string"
    result, chunks = render(wrapper.format(text), "append", size=20, translate=str.upper)
    assert len(chunks) > 1
    assert result == wrapper.format(text) + "\n\n" + wrapper.format(text).upper()


def test_stitch_one_paragraph_across_byte_limited_chunks():
    source = "a" * 90
    result, chunks = render(source, "append", size=20, translate=str.upper)
    assert len(chunks) > 1
    assert result == source + "\n\n" + source.upper()


def test_missing_paragraph_does_not_shift_later_chunks():
    source = "Alpha\n\nBeta\n\nAlpha more"
    result, chunks = render(source, "append", size=12, translate=lambda text: {
        "Alpha\n\nBeta": "甲乙", "Alpha more": "下一段"
    }[text])
    assert chunks == ["Alpha\n\nBeta", "Alpha more"]
    assert result == "Alpha\n\nBeta\n\n甲乙\n\nAlpha more\n\n下一段"


def test_crlf_and_empty_translation():
    source = "Alpha\r\n\r\nBeta\r\n"
    assert render(source, "append")[0] == "Alpha\r\n\r\n甲\r\n\r\nBeta\r\n\r\n乙\r\n"
    assert render(source, "prepend", translate=lambda _: "")[0] == source


@pytest.mark.parametrize("options, expected", [({}, "replace"), ({"insert_mode": "append"}, "append")])
def test_markdown_workflow_insert_mode(options, expected):
    params = MarkdownWorkflowParams(workflow_type="markdown_based", convert_engine="identity",
                                    skip_translate=True, **options)
    config = create_workflow_from_payload(params).config.translator_config
    assert config.insert_mode == expected
    document = MarkdownDocument(suffix=".md", content=b"Alpha\n\nBeta")
    MDTranslator(config).translate(document)
    assert document.content == b"Alpha\n\nBeta"

@pytest.mark.parametrize("marker", ["`", "~"])
@pytest.mark.parametrize("size", [20, 5000])
@pytest.mark.parametrize("mode", ["append", "prepend"])
def test_long_fence_keeps_inner_examples_intact(marker, size, mode):
    source = f"{marker * 4}md\n{marker * 3}text\nAlpha\n\nBeta\n{marker * 3}\n{marker * 4}"
    translated = source.replace("Alpha", "甲").replace("Beta", "乙")
    output, requests = render(source, mode, size=size)
    assert output == "\n\n".join([source, translated] if mode == "append" else [translated, source])
    assert requests == render(source, "replace", size=size)[1]


@pytest.mark.parametrize("marker", ["```", "~~~"])
def test_inline_fence_marker_is_not_a_closing_line(marker):
    example = f"{marker}md\r\nAlpha {marker} example\r\n\r\nBeta\r\n{marker}"
    translated = example.replace("Alpha", "甲").replace("Beta", "乙")
    output, _ = render(example + "\r\n\r\nAlpha", "append")
    assert output == "\r\n\r\n".join([example, translated, "Alpha", "甲"])


@pytest.mark.parametrize("first", [
    "<table><tr><td><table><tr><td>Alpha</td></tr></table>",
    "<table><tr><td>Alpha <!-- </table> -->",
])
@pytest.mark.parametrize("size", [20, 5000])
def test_inner_table_end_does_not_split_bilingual_output(first, size):
    table = first + "\n\nBeta</td></tr></table>"
    translated = table.replace("Alpha", "甲").replace("Beta", "乙")
    output, _ = render(table + "\n\nAlpha", "append", size=size)
    assert output == "\n\n".join([table, translated, "Alpha", "甲"])


def test_literal_table_tag_in_fenced_example_does_not_hide_next_gap():
    example = "~~~~md\n~~~html\nAlpha <table>\n\nBeta\n~~~\n~~~~"
    translated = example.replace("Alpha", "甲").replace("Beta", "乙")
    output, _ = render(example + "\n\nAlpha", "prepend", size=20)
    assert output == "\n\n".join([translated, example, "甲", "Alpha"])
