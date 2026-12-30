import base64
from io import BytesIO
from pathlib import Path
from xml.etree import ElementTree as ET
from zipfile import ZIP_STORED, ZipFile

import pytest
from pydantic import ValidationError

from docutranslate.core.factory import create_workflow_from_payload
from docutranslate.core.params import resolve_payload
from docutranslate.sdk import Client
from docutranslate.server.core import TranslationService

PNG = "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII="
COVER = "data:image/png;base64," + PNG


def test_sdk_exports_book_and_cover_from_markdown(tmp_path):
    source = tmp_path / "test.md"
    source.write_text("# Hello\n\nA **bold** word.\n\n## 结束\n\nTail", encoding="utf-8")
    result = Client().translate(str(source), skip_translate=True, epub_exporter_options={
        "title": "书 & <Book>", "author": "A & B", "language": "zh-CN", "cover_image": COVER,
    })
    assert "epub" in result.supported_formats
    assert base64.b64decode(result.export()) == source.read_bytes()
    saved = result.save(str(tmp_path), fmt="epub")
    assert Path(saved).suffix == ".epub"

    for data in (Path(saved).read_bytes(), base64.b64decode(result.export("epub"))):
        with ZipFile(BytesIO(data)) as book:
            first = book.infolist()[0]
            assert first.filename == "mimetype" and first.compress_type == ZIP_STORED
            assert book.read(first) == b"application/epub+zip"
            container = ET.fromstring(book.read("META-INF/container.xml"))
            package = container.find(".//{*}rootfile").attrib["full-path"]
            opf = ET.fromstring(book.read(package))
            assert opf.findtext(".//{*}title") == "书 & <Book>"
            assert opf.findtext(".//{*}creator") == "A & B"
            assert opf.findtext(".//{*}language") == "zh-CN"
            items = {node.get("id"): node for node in opf.findall(".//{*}item")}
            assert all(n.get("idref") in items for n in opf.findall(".//{*}itemref"))
            for item in items.values():
                content = book.read(package.rpartition("/")[0] + "/" + item.get("href"))
                if item.get("properties") == "cover-image":
                    assert content == base64.b64decode(PNG)
                elif item.get("properties") == "nav":
                    assert [a.text for a in ET.fromstring(content).findall(".//{*}a")] == ["Hello", "结束"]
            assert any(item.get("properties") == "cover-image" for item in items.values())
            assert any(item.get("properties") == "nav" for item in items.values())
            assert ET.fromstring(book.read("EPUB/content.xhtml")).findtext(".//{*}strong") == "bold"


@pytest.mark.asyncio
async def test_zip_images_are_local_and_reused(tmp_path):
    source = tmp_path / "source.zip"
    with ZipFile(source, "w") as archive:
        archive.writestr("text.md", "# Title\n\n![a](pic.png) ![b](pic.png)\n\n![fallback](https://example.invalid/a.png)")
        archive.writestr("pic.png", base64.b64decode(PNG))
    result = await Client().translate_async(str(source), skip_translate=True, epub_exporter_options={})
    with ZipFile(BytesIO(base64.b64decode(result.export("epub")))) as book:
        page = ET.fromstring(book.read("EPUB/content.xhtml"))
        images = page.findall(".//{*}img")
        assert len(images) == 2
        assert images[0].get("src") == images[1].get("src")
        assert book.read("EPUB/" + images[0].get("src")) == base64.b64decode(PNG)
        assert "fallback" in "".join(page.itertext())
        assert len([n for n in book.namelist() if n.endswith(".png")]) == 1


def test_disabled_by_default_and_available_to_server(tmp_path):
    source = tmp_path / "test.md"
    source.write_text("No heading", encoding="utf-8")
    assert "epub" not in Client().translate(str(source), skip_translate=True).supported_formats
    for enabled in (False, True):
        payload = resolve_payload({"skip_translate": True, "epub_exporter_options": {} if enabled else None}, "test.md")
        workflow = create_workflow_from_payload(payload)
        exports = TranslationService()._build_export_map(workflow, "test", False)
        assert ("epub" in exports) is enabled
        if enabled:
            workflow.read_path(str(source)).translate()
            export, name, text_mode = exports["epub"]
            assert name == "test_translated.epub" and not text_mode
            with ZipFile(BytesIO(export())) as book:
                assert ET.fromstring(book.read("EPUB/package.opf")).findtext(".//{*}title") == "test"


def test_heading_targets_keep_links_and_exclude_active_content(tmp_path):
    source = tmp_path / "links.md"
    source.write_text(
        '# Intro\n\n[Jump](#next)\n\n## Next\n\n<script>discard()</script>\n\n'
        '<p id="x">First</p><p id="x">Second</p><p id="y">Third</p>',
        encoding="utf-8",
    )
    result = Client().translate(str(source), skip_translate=True, epub_exporter_options={})
    with ZipFile(BytesIO(base64.b64decode(result.export("epub")))) as book:
        page = ET.fromstring(book.read("EPUB/content.xhtml"))
        assert page.find(".//{*}script") is None
        ids = [n.get("id") for n in page.iter() if n.get("id")]
        assert len(ids) == len(set(ids))
        assert page.find(".//{*}a").get("href") == "#" + page.find(".//{*}h2").get("id")
        toc = ET.fromstring(book.read("EPUB/nav.xhtml"))
        assert all(a.get("href").split("#")[-1] in ids for a in toc.findall(".//{*}a"))


@pytest.mark.parametrize("cover", ["cover.png", "https://example.invalid/image.jpg", "data:image/png;base64,YWJj"])
def test_invalid_cover_rejected(cover):
    with pytest.raises(ValidationError):
        resolve_payload({"skip_translate": True, "epub_exporter_options": {"cover_image": cover}}, "test.md")

def test_unicode_heading_links_and_numbered_lists_survive_epub_export(tmp_path):
    source = tmp_path / "chapter.md"
    source.write_text(
        "## 引言\n\n[原文](#引言) [encoded](#%E5%BC%95%E8%A8%80)\n\n"
        "## Café\n\n[ASCII](#cafe) [Unicode](#café) [missing](#absent)\n\n"
        "7. Seven\n8. Eight\n\n- Bullet\n\n"
        '<ol start="42"><li value="55">Next</li></ol>',
        encoding="utf-8",
    )
    result = Client().translate(str(source), skip_translate=True, epub_exporter_options={})
    with ZipFile(BytesIO(base64.b64decode(result.export("epub")))) as book:
        page = ET.fromstring(book.read("EPUB/content.xhtml"))
    first, second = ["#" + h.get("id") for h in page.findall(".//{*}h2")]
    assert [link.get("href") for link in page.findall(".//{*}a")] == [first, first, second, second, None]
    numbered, explicit = page.findall(".//{*}ol")
    assert numbered.get("start") == "7" and len(numbered) == 2
    assert page.findtext(".//{*}ul/{*}li") == "Bullet"
    assert explicit.get("start") == "42" and explicit[0].get("value") == "55"


@pytest.mark.parametrize("data", [b"\x89PNG\r\n\x1a\n", b"\xff\xd8\xff", b"GIF87a", b"GIF89a"])
def test_signature_only_cover_is_rejected_and_inline_image_uses_alt(tmp_path, data):
    url = "data:image/png;base64," + base64.b64encode(data).decode()
    with pytest.raises(ValidationError):
        resolve_payload({"skip_translate": True, "epub_exporter_options": {"cover_image": url}}, "test.md")
    source = tmp_path / "test.md"
    source.write_text(f"![Replacement]({url})", encoding="utf-8")
    result = Client().translate(str(source), skip_translate=True, epub_exporter_options={})
    with ZipFile(BytesIO(base64.b64decode(result.export("epub")))) as book:
        page = ET.fromstring(book.read("EPUB/content.xhtml"))
        assert "Replacement" in "".join(page.itertext())
        assert not any(name.startswith("EPUB/images/") for name in book.namelist())
