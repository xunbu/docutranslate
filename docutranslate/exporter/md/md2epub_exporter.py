# SPDX-License-Identifier: MPL-2.0
"""Offline EPUB 3 export for an already translated Markdown document."""
import base64
import binascii
import re
from dataclasses import dataclass
from datetime import datetime, timezone
from io import BytesIO
from urllib.parse import unquote
from uuid import uuid4
from zipfile import ZIP_DEFLATED, ZIP_STORED, ZipFile

import markdown
from lxml import etree as ET, html
from markdown.extensions.toc import slugify_unicode
from PIL import Image

from docutranslate.exporter.md.base import MDExporter, MDExporterConfig
from docutranslate.ir.document import Document
from docutranslate.ir.markdown_document import MarkdownDocument

XHTML = "http://www.w3.org/1999/xhtml"
EPUB = "http://www.idpf.org/2007/ops"
DC = "http://purl.org/dc/elements/1.1/"
OPF = "http://www.idpf.org/2007/opf"
CONTAINER = b"""<?xml version="1.0" encoding="UTF-8"?>
<container version="1.0" xmlns="urn:oasis:names:tc:opendocument:xmlns:container">
  <rootfiles><rootfile full-path="EPUB/package.opf" media-type="application/oebps-package+xml"/></rootfiles>
</container>"""
HEADINGS = ("h1", "h2", "h3", "h4", "h5", "h6")
TEXT_TAGS = frozenset("""
    p br hr pre code blockquote div span a img em strong b i u s del ins sup sub small mark kbd
    ul ol li dl dt dd table caption thead tbody tfoot tr th td figure figcaption abbr cite q samp
""".split()).union(HEADINGS)


@dataclass(kw_only=True)
class MD2EpubExporterConfig(MDExporterConfig):
    title: str | None = None
    author: str | None = None
    language: str = "und"
    cover_image: str | None = None


def decode_image(url: str) -> tuple[str, bytes] | None:
    """Only consume inline images, including those embedded by the ZIP reader."""
    header, _, payload = url.partition(",")
    if not header.lower().startswith("data:image/") or not header.lower().endswith(";base64"):
        return None
    try:
        data = base64.b64decode("".join(payload.split()), validate=True)
    except (ValueError, binascii.Error):
        return None
    # A matching signature alone does not make a usable cover or illustration.
    try:
        with Image.open(BytesIO(data), formats=("PNG", "JPEG", "GIF")) as image:
            kind = image.format.lower()
            image.verify()
    except (OSError, SyntaxError, ValueError, Image.DecompressionBombError):
        return None
    return kind, data


def _xml(root):
    return ET.tostring(root, encoding="UTF-8", xml_declaration=True)


def _page(title, language, body):
    root = ET.Element("html", nsmap={None: XHTML, "epub": EPUB}, lang=language)
    root.set("{http://www.w3.org/XML/1998/namespace}lang", language)
    head = ET.SubElement(root, "head")
    ET.SubElement(head, "title").text = title
    ET.SubElement(head, "style").text = (
        "img { max-width: 100%; height: auto; } pre { white-space: pre-wrap; } "
        "table { border-collapse: collapse; } th, td { border: 1px solid; padding: .25em; }"
    )
    root.append(body)
    return _xml(root)


def _content(source, images):
    markup = markdown.markdown(source, extensions=["tables", "fenced_code", "toc", "sane_lists"])
    body = html.fragment_fromstring(markup, create_parent="body")
    for node in body.xpath(".//script|.//style|.//iframe|.//object|.//template|.//comment()"):
        node.drop_tree()

    # Give targets stable XML IDs, including headings with non-Latin text.
    anchors = {}
    heading_aliases = {}
    headings = []
    for index, node in enumerate(list(body.iterdescendants()), start=1):
        if node.tag not in TEXT_TAGS:
            node.drop_tag()
            continue
        attrs = dict(node.attrib)
        node.attrib.clear()
        if attrs.get("id") or node.tag in HEADINGS:
            target = f"section-{index}"
            node.set("id", target)
            if attrs.get("id"):
                anchors.setdefault(attrs["id"], target)
            if node.tag in HEADINGS:
                label = " ".join(node.text_content().split())
                if label:
                    headings.append((target, label))
                    # Keep the original ASCII slugs and explicit IDs authoritative.
                    heading_aliases.setdefault(slugify_unicode(label, "-"), target)
        if node.tag == "img":
            image = decode_image(attrs.get("src", ""))
            alt = attrs.get("alt", "")
            if image is None:
                node.tag, node.text = "span", alt
            else:
                name = images.setdefault(image, f"images/{len(images)}.{image[0]}")
                node.set("src", name)
                node.set("alt", alt)
        elif node.tag == "a":
            href = attrs.get("href", "")
            if href.startswith(("#", "https://", "http://", "mailto:")):
                node.set("href", href)
        elif node.tag in ("ol", "li"):
            key = "start" if node.tag == "ol" else "value"
            if re.fullmatch(r"-?[0-9]+", attrs.get(key, "")):
                node.set(key, attrs[key])
        elif node.tag in ("td", "th"):
            for key in ("rowspan", "colspan"):
                if re.fullmatch(r"[1-9][0-9]*", attrs.get(key, "")):
                    node.set(key, attrs[key])
    for link in body.iter("a"):
        href = link.get("href", "")
        if href.startswith("#"):
            fragment = unquote(href[1:])
            target = anchors.get(href[1:]) or anchors.get(fragment) or heading_aliases.get(fragment)
            if fragment and target:
                link.set("href", "#" + target)
            else:
                del link.attrib["href"]
    return body, headings


class MD2EpubExporter(MDExporter):
    def export(self, document: MarkdownDocument) -> Document:
        config = self.config or MD2EpubExporterConfig()
        images = {}
        body, headings = _content(document.content.decode("utf-8-sig"), images)
        title = config.title or (headings[0][1] if headings else document.stem) or "Untitled"
        cover = decode_image(config.cover_image) if config.cover_image else None
        if cover:
            image = images.setdefault(cover, f"images/cover.{cover[0]}")
            body.insert(0, ET.Element("img", src=image, alt=title))

        nav_body = ET.Element("body")
        nav = ET.SubElement(nav_body, "nav")
        nav.set(f"{{{EPUB}}}type", "toc")
        ET.SubElement(nav, "h1").text = title
        toc = ET.SubElement(nav, "ol")
        for anchor, label in headings or [("", title)]:
            href = "content.xhtml" + (f"#{anchor}" if anchor else "")
            ET.SubElement(ET.SubElement(toc, "li"), "a", href=href).text = label

        package = ET.Element("package", nsmap={None: OPF, "dc": DC}, version="3.0")
        package.set("unique-identifier", "book-id")
        meta = ET.SubElement(package, "metadata")
        ET.SubElement(meta, f"{{{DC}}}identifier", id="book-id").text = uuid4().urn
        ET.SubElement(meta, f"{{{DC}}}title").text = title
        ET.SubElement(meta, f"{{{DC}}}language").text = config.language
        if config.author:
            ET.SubElement(meta, f"{{{DC}}}creator").text = config.author
        modified = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        ET.SubElement(meta, "meta", property="dcterms:modified").text = modified
        manifest = ET.SubElement(package, "manifest")
        for name in ("content", "nav"):
            item = ET.SubElement(manifest, "item", id=name, href=name + ".xhtml")
            item.set("media-type", "application/xhtml+xml")
            if name == "nav":
                item.set("properties", "nav")
        ET.SubElement(ET.SubElement(package, "spine"), "itemref", idref="content")

        output = BytesIO()
        with ZipFile(output, "w", compression=ZIP_DEFLATED) as book:
            book.writestr("mimetype", b"application/epub+zip", compress_type=ZIP_STORED)
            book.writestr("META-INF/container.xml", CONTAINER)
            book.writestr("EPUB/content.xhtml", _page(title, config.language, body))
            book.writestr("EPUB/nav.xhtml", _page(title, config.language, nav_body))
            for index, (image, name) in enumerate(images.items()):
                kind, data = image
                item = ET.SubElement(manifest, "item", id=f"image-{index}", href=name)
                item.set("media-type", "image/" + kind)
                if image == cover:
                    item.set("properties", "cover-image")
                book.writestr("EPUB/" + name, data, compress_type=ZIP_STORED)
            book.writestr("EPUB/package.opf", _xml(package))
        return Document.from_bytes(output.getvalue(), suffix=".epub", stem=document.stem)
