"""A Word file with one letter on each page. It only needs paragraphs, so it is put together here."""

from __future__ import annotations

import io
import re
import zipfile
from datetime import date
from xml.sax.saxutils import escape

MIME = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
OFFICE = "application/vnd.openxmlformats-officedocument.wordprocessingml"
RELATED = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
WORDS = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'
HEAD = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
LINKS = f'{HEAD}<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">%s</Relationships>'
LINK = f'<Relationship Id="rId1" Type="{RELATED}/%s" Target="%s"/>'

PARTS = {
    "[Content_Types].xml": f'''{HEAD}<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">
<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>
<Default Extension="xml" ContentType="application/xml"/>
<Override PartName="/word/document.xml" ContentType="{OFFICE}.document.main+xml"/>
<Override PartName="/word/styles.xml" ContentType="{OFFICE}.styles+xml"/></Types>''',
    "_rels/.rels": LINKS % LINK % ("officeDocument", "word/document.xml"),
    "word/_rels/document.xml.rels": LINKS % LINK % ("styles", "styles.xml"),
    "word/styles.xml": f"""{HEAD}<w:styles {WORDS}><w:docDefaults>
<w:rPrDefault><w:rPr><w:rFonts w:ascii="Calibri" w:hAnsi="Calibri" w:cs="Calibri"/><w:sz w:val="22"/></w:rPr></w:rPrDefault>
<w:pPrDefault><w:pPr><w:spacing w:after="200" w:line="264" w:lineRule="auto"/></w:pPr></w:pPrDefault></w:docDefaults>
<w:style w:type="paragraph" w:default="1" w:styleId="Normal"><w:name w:val="Normal"/></w:style></w:styles>""",
}
# American paper with an inch around it
PAGE = (
    '<w:sectPr><w:pgSz w:w="12240" w:h="15840"/><w:pgMar w:top="1440" w:right="1440" w:bottom="1440" w:left="1440" '
    'w:header="720" w:footer="720" w:gutter="0"/></w:sectPr>'
)
UNWRITABLE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\ud800-\udfff\ufffe\uffff]")  # what no XML file can hold


LINE = '<w:ind w:left="360" w:hanging="360"/>'  # a line of a list hangs under its dash


def typed(text: str, how: str = "", bold: bool = False) -> str:
    """One paragraph. `how` is what it does on the page."""
    lines = escape(UNWRITABLE.sub("", text)).split("\n")
    words = "<w:br/>".join(f'<w:t xml:space="preserve">{line}</w:t>' for line in lines)
    words = (
        words.replace('preserve">- ', 'preserve">-</w:t><w:tab/><w:t xml:space="preserve">', 1)
        if LINE in how
        else words
    )
    return f"<w:p><w:pPr>{how}</w:pPr><w:r>{'<w:rPr><w:b/></w:rPr>' if bold else ''}{words}</w:r></w:p>"


def paragraph(text: str) -> str:
    if text.startswith("- "):
        *lines, last = text.split("\n")
        close = f'<w:spacing w:after="60"/>{LINE}'
        return "".join(typed(line, close) for line in lines) + typed(last, LINE)
    if text.startswith("Subject: "):  # which only an email needs to say
        return typed(text.removeprefix("Subject: "), bold=True)
    return typed(text)


def document(letters: list[str], day: date) -> bytes:
    """Every letter with the day on top, each one on a page of its own."""
    body = []
    for i, letter in enumerate(letters):
        body.append(typed(f"{day:%B} {day.day}, {day.year}", "<w:pageBreakBefore/>" if i else ""))
        body += map(paragraph, letter.split("\n\n"))
    file = io.BytesIO()
    with zipfile.ZipFile(file, "w", zipfile.ZIP_DEFLATED) as out:
        for name, text in PARTS.items():
            out.writestr(name, text)
        out.writestr(
            "word/document.xml", f"{HEAD}<w:document {WORDS}><w:body>{''.join(body)}{PAGE}</w:body></w:document>"
        )
    return file.getvalue()
