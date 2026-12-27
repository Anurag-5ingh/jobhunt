"""Minimal stdlib .xlsx writer/reader: one or more sheets, bold header, hyperlinks, dropdowns, filter, frozen header."""
from __future__ import annotations

import re
import zipfile
from pathlib import Path
from typing import List, Optional
from xml.sax.saxutils import escape


class Link:
    def __init__(self, url: str, text: str):
        self.url, self.text = url, text


def _col(i: int) -> str:
    s = ""
    i += 1
    while i:
        i, r = divmod(i - 1, 26)
        s = chr(65 + r) + s
    return s


def _cell(ref: str, v, style: int = 0) -> str:
    if v is None or v == "":
        return f'<c r="{ref}" s="{style}"/>' if style else ""
    if isinstance(v, Link):
        url = v.url.replace('"', '""')
        text = v.text.replace('"', '""')
        formula = 'HYPERLINK("%s","%s")' % (url, text)
        return f'<c r="{ref}" s="2" t="str"><f>{escape(formula)}</f><v>{escape(v.text)}</v></c>'
    return f'<c r="{ref}" s="{style}" t="inlineStr"><is><t xml:space="preserve">{escape(str(v))}</t></is></c>'


def _sheet_xml(headers: List[str], rows: List[list], widths: List[int], dropdowns: Optional[dict]) -> str:
    last = _col(len(headers) - 1)
    xml_rows = ['<row r="1">' + "".join(_cell(f"{_col(i)}1", h, 1) for i, h in enumerate(headers)) + "</row>"]
    for r, row in enumerate(rows, start=2):
        xml_rows.append(f'<row r="{r}">' + "".join(_cell(f"{_col(i)}{r}", v) for i, v in enumerate(row)) + "</row>")
    nrows = max(len(rows) + 1, 2)
    cols = "".join(f'<col min="{i + 1}" max="{i + 1}" width="{w}" customWidth="1"/>' for i, w in enumerate(widths))
    dv = ""
    if dropdowns:
        items = "".join(
            f'<dataValidation type="list" allowBlank="1" sqref="{_col(c)}2:{_col(c)}1000">'
            f'<formula1>"{escape(",".join(vals))}"</formula1></dataValidation>' for c, vals in dropdowns.items())
        dv = f'<dataValidations count="{len(dropdowns)}">{items}</dataValidations>'
    return ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
            '<sheetViews><sheetView workbookViewId="0"><pane ySplit="1" topLeftCell="A2" activePane="bottomLeft" state="frozen"/>'
            f"</sheetView></sheetViews><cols>{cols}</cols><sheetData>{''.join(xml_rows)}</sheetData>"
            f'<autoFilter ref="A1:{last}{nrows - 1 if rows else 1}"/>{dv}</worksheet>')


STYLES = (
    '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
    '<styleSheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
    '<fonts count="3"><font><sz val="11"/><name val="Calibri"/></font>'
    '<font><b/><sz val="11"/><color rgb="FFFFFFFF"/><name val="Calibri"/></font>'
    '<font><u/><sz val="11"/><color rgb="FF0563C1"/><name val="Calibri"/></font></fonts>'
    '<fills count="3"><fill><patternFill patternType="none"/></fill><fill><patternFill patternType="gray125"/></fill>'
    '<fill><patternFill patternType="solid"><fgColor rgb="FF1F4E78"/></patternFill></fill></fills>'
    '<borders count="1"><border/></borders><cellStyleXfs count="1"><xf/></cellStyleXfs>'
    '<cellXfs count="3"><xf/><xf fontId="1" fillId="2" applyFont="1" applyFill="1"/><xf fontId="2" applyFont="1"/></cellXfs>'
    '</styleSheet>')


def write_book(path: Path, sheets: List[dict]) -> None:
    """sheets: [{name, headers, rows, widths, dropdowns?}]; the first sheet is the one read_rows() reads back."""
    ct, wb, rels, defined, files = [], [], [], [], {}
    for n, sh in enumerate(sheets, start=1):
        name, last, nrows = escape(sh["name"]), _col(len(sh["headers"]) - 1), max(len(sh["rows"]) + 1, 2)
        files[f"xl/worksheets/sheet{n}.xml"] = _sheet_xml(sh["headers"], sh["rows"], sh["widths"], sh.get("dropdowns"))
        ct.append(f'<Override PartName="/xl/worksheets/sheet{n}.xml" '
                  'ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>')
        wb.append(f'<sheet name="{name}" sheetId="{n}" r:id="rId{n}"/>')
        rels.append(f'<Relationship Id="rId{n}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" '
                    f'Target="worksheets/sheet{n}.xml"/>')
        defined.append(f'<definedName name="_xlnm._FilterDatabase" localSheetId="{n - 1}" hidden="1">'
                       f"'{name}'!$A$1:${last}${nrows - 1 if sh['rows'] else 1}</definedName>")
    files.update({
        "[Content_Types].xml":
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
            '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
            '<Default Extension="xml" ContentType="application/xml"/>'
            '<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
            + "".join(ct) +
            '<Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/>'
            "</Types>",
        "_rels/.rels":
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/>'
            "</Relationships>",
        "xl/workbook.xml":
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
            'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
            f'<sheets>{"".join(wb)}</sheets><definedNames>{"".join(defined)}</definedNames></workbook>',
        "xl/_rels/workbook.xml.rels":
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">' + "".join(rels) +
            f'<Relationship Id="rId{len(sheets) + 1}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/>'
            "</Relationships>",
        "xl/styles.xml": STYLES,
    })
    tmp = Path(path).with_suffix(".tmp")
    with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as z:
        for name, data in files.items():
            z.writestr(name, data)
    tmp.replace(path)


def write(path: Path, headers: List[str], rows: List[list], widths: List[int],
          dropdowns: Optional[dict] = None, sheet: str = "Sheet1") -> None:
    """Single-sheet workbook. dropdowns: {column_index: [allowed values]}"""
    write_book(path, [{"name": sheet, "headers": headers, "rows": rows, "widths": widths, "dropdowns": dropdowns}])


def read_rows(path: Path) -> List[List[str]]:
    """Read cell text back (handles our inline strings and Excel's shared strings after a user edit/save)."""
    with zipfile.ZipFile(path) as z:
        names = z.namelist()
        shared = []
        if "xl/sharedStrings.xml" in names:
            sx = z.read("xl/sharedStrings.xml").decode()
            shared = [re.sub(r"<[^>]+>", "", si) for si in re.findall(r"<si>(.*?)</si>", sx, re.S)]
        # the first sheet (Applications); Excel keeps sheet1.xml for it after a save
        sheet = "xl/worksheets/sheet1.xml" if "xl/worksheets/sheet1.xml" in names else \
            sorted(n for n in names if n.startswith("xl/worksheets/sheet"))[0]
        xml = z.read(sheet).decode()
    out = []
    for row in re.findall(r"<row[^>]*>(.*?)</row>", xml, re.S):
        cells = {}
        for ref, attrs, body in re.findall(r'<c r="([A-Z]+)\d+"([^>]*?)(?:/>|>(.*?)</c>)', row, re.S):
            m = re.search(r"<t[^>]*>(.*?)</t>", body or "", re.S) or re.search(r"<v>(.*?)</v>", body or "", re.S)
            text = m.group(1) if m else ""
            if 't="s"' in attrs and text.isdigit():
                text = shared[int(text)]
            col = sum((ord(ch) - 64) * 26 ** i for i, ch in enumerate(reversed(ref))) - 1
            cells[col] = re.sub(r"&amp;", "&", re.sub(r"&lt;", "<", re.sub(r"&gt;", ">", text)))
        out.append([cells.get(i, "") for i in range(max(cells) + 1)] if cells else [])
    return out
