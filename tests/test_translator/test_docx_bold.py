from io import BytesIO

import docx
import pytest
from docx.oxml.ns import qn

from docutranslate.ir.document import Document
from docutranslate.translator.ai_translator.docx_translator import (
    DocxTranslator, DocxTranslatorConfig,
)


def _translate(source, mode="replace"):
    stream = BytesIO()
    source.save(stream)
    translator = DocxTranslator(DocxTranslatorConfig(skip_translate=True, insert_mode=mode))
    doc, elements, originals = translator._pre_translate(Document(".docx", stream.getvalue()))
    translated = [s.upper() for s in originals]
    result = translator._after_translate(doc, elements, translated, originals)
    return docx.Document(BytesIO(result)), originals


@pytest.mark.parametrize("mode", ["replace", "append", "prepend"])
def test_bold_word_inside_sentence(mode):
    source = docx.Document()
    paragraph = source.add_paragraph("one ")
    paragraph.add_run("tw").bold = True
    last = paragraph.add_run("o")
    last.bold = True
    last._r.rPr.b.set(qn("w:val"), "true")
    paragraph.add_run(" three")

    output, originals = _translate(source, mode)
    assert originals == ["one ", "two", " three"]
    translated, = [p for p in output.paragraphs if p.text == "ONE TWO THREE"]
    assert [(r.text, r.bold) for r in translated.runs] == [
        ("ONE ", None), ("TWO", True), (" THREE", None),
    ]
    if mode != "replace":
        original, = [p for p in output.paragraphs if p.text == "one two three"]
        assert [r.bold for r in original.runs] == [None, True, True, None]


def test_explicit_bold_off_inside_bold_paragraph():
    source = docx.Document()
    source.styles["Normal"].font.bold = True
    paragraph = source.add_paragraph()
    paragraph.add_run("on ").bold = True
    paragraph.add_run("off ").bold = False
    paragraph.add_run("inherited")

    output, originals = _translate(source)
    assert originals == ["on ", "off ", "inherited"]
    assert [r.bold for r in output.paragraphs[0].runs] == [True, False, None]


def test_character_style_and_complex_script_bold_in_table():
    source = docx.Document()
    paragraph = source.add_table(rows=1, cols=1).cell(0, 0).paragraphs[0]
    paragraph.add_run("a")
    paragraph.add_run("b", style="Strong")
    paragraph.add_run("c", style="Emphasis")
    paragraph.add_run("نص").font.cs_bold = True
    paragraph.add_run("عادي").font.cs_bold = False

    output, originals = _translate(source)
    assert originals == ["a", "b", "c", "نص", "عادي"]
    runs = output.tables[0].cell(0, 0).paragraphs[0].runs
    assert [r.style.name for r in runs[1:3]] == ["Strong", "Emphasis"]
    assert [r.font.cs_bold for r in runs[-2:]] == [True, False]
