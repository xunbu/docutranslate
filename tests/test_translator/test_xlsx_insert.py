from io import BytesIO

import openpyxl
import pytest

from docutranslate.ir.document import Document
from docutranslate.translator.ai_translator.xlsx_translator import (
    XlsxTranslator, XlsxTranslatorConfig,
)


class _EchoCodes:
    def send_segments(self, texts, chunk_size):
        return ["市场" if text == "Market" else text for text in texts]


@pytest.mark.parametrize("regions", [None, ["A1:E1"]])
@pytest.mark.parametrize("mode,market", [
    ("append", "Market / 市场"),
    ("prepend", "市场 / Market"),
    ("replace", "市场"),
])
def test_unchanged_excel_text_appears_once(regions, mode, market):
    workbook = openpyxl.Workbook()
    workbook.active.append(["FW26", "-0.4", "/", "AC", "Market", 1.5, "=F1*2"])
    stream = BytesIO()
    workbook.save(stream)
    document = Document(".xlsx", stream.getvalue())
    translator = XlsxTranslator(XlsxTranslatorConfig(
        skip_translate=True, insert_mode=mode, separator=" / ", translate_regions=regions,
    ))
    translator.translate_agent = _EchoCodes()
    translator.translate(document)

    result = openpyxl.load_workbook(BytesIO(document.content))
    assert [c.value for c in result.active[1]] == ["FW26", "-0.4", "/", "AC", market, 1.5, "=F1*2"]


def test_unchanged_comparison_uses_the_xml_text_without_folding_case():
    translator = XlsxTranslator(XlsxTranslatorConfig(skip_translate=True, insert_mode="append"))
    assert translator._apply_insert_mode("GBI", "GBI\x01") == "GBI"
    assert translator._apply_insert_mode("AC", "ac") == "AC\nac"
