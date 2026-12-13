"""Phase 1: turn PDF manuals into small sections we can search later.

Run:  python ingest.py
Reads  manuals.json and the PDFs in data/manuals/
Writes data/sections.jsonl (one section per line)

Two kinds of section come out:
  * fault sections: one per fault code, read from the manual's fault tables
  * text sections: the rest of the manual, split at headings
"""
import json
import re
import unicodedata
from collections import Counter
from pathlib import Path

import pymupdf

ROOT = Path(__file__).parent
MANUAL_DIR = ROOT / "data" / "manuals"
OUTPUT = ROOT / "data" / "sections.jsonl"

MAX_CHARS = 1500  # search models read only a limited amount of text at once
MARGIN = 0.06     # ignore the top and bottom 6% of a page (headers, footers)


def clean(text):
    """Tidy text from a PDF: join hyphenated words, fix odd characters."""
    text = re.sub(r"(\w)-\n(\w)", r"\1\2", text or "")    # "val-\nue" -> "value"
    text = unicodedata.normalize("NFKC", text)            # "ﬀ" -> "ff"
    text = re.sub(r"[-�]", "•", text)    # symbol-font bullets
    text = " ".join(text.split())
    # "W A R N I N G" -> "WARNING"
    return re.sub(r"\b(?:[A-Z] ){3,}[A-Z]\b", lambda m: m.group(0).replace(" ", ""), text)


def is_inside(bbox, boxes):
    """True if the middle of bbox is inside one of the boxes."""
    x = (bbox[0] + bbox[2]) / 2
    y = (bbox[1] + bbox[3]) / 2
    return any(box.contains(pymupdf.Point(x, y)) for box in boxes)


def read_page(page, page_number, manual):
    """Read one page.

    Returns (lines, fault_tables):
      lines        - normal text lines, plus other tables as "a | b | c" lines
      fault_tables - the fault tables on this page, as lists of rows
    """
    top = page.rect.height * MARGIN
    bottom = page.rect.height * (1 - MARGIN)

    fault_tables, other_tables, boxes = [], [], []
    for table in page.find_tables().tables:
        rows = [[clean(cell) for cell in row] for row in table.extract()]
        boxes.append(pymupdf.Rect(table.bbox))
        if rows and re.fullmatch(manual["table_header"], rows[0][0], re.I):
            fault_tables.append(rows)
        else:
            other_tables.append((table.bbox[1], rows))

    lines = []
    for block in page.get_text("dict", sort=True)["blocks"]:
        for line in block.get("lines", []):  # image blocks have no lines
            text = clean("".join(span["text"] for span in line["spans"]))
            y = line["bbox"][1]
            if not text or y < top or y > bottom or is_inside(line["bbox"], boxes):
                continue
            size = max(span["size"] for span in line["spans"])
            lines.append({"text": text, "size": size, "page": page_number, "y": y})

    # Other tables (specs, ratings...) become one text line per row.
    # Size 0 means "never a heading".
    for table_top, rows in other_tables:
        for number, row in enumerate(rows):
            text = " | ".join(cell for cell in row if cell)
            if text:
                y = table_top + number * 0.01  # keep rows in order
                lines.append({"text": text, "size": 0, "page": page_number, "y": y})

    lines.sort(key=lambda line: line["y"])
    return lines, fault_tables


def body_font_size(lines):
    """The most common font size (counted by characters) is normal text."""
    sizes = Counter()
    for line in lines:
        if line["size"]:
            sizes[round(line["size"], 1)] += len(line["text"])
    return sizes.most_common(1)[0][0]


def is_wrapped_heading(line, last_heading):
    """True if line is the second line of a heading that wrapped."""
    return (
        last_heading is not None
        and line["page"] == last_heading["page"]
        and abs(line["size"] - last_heading["size"]) < 0.5
        and 0 < line["y"] - last_heading["y"] < 2.5 * line["size"]
    )


def text_sections(lines):
    """Split normal text into sections, starting a new one at each heading."""
    if not lines:
        return []
    heading_size = body_font_size(lines) + 1.5

    sections = []
    current = None
    last_heading = None
    for line in lines:
        # A heading is big text with at least 3 letters (not "-" or "OK").
        letters = sum(char.isalpha() for char in line["text"])
        is_heading = line["size"] >= heading_size and letters >= 3
        if is_heading and current and not current["body"] and is_wrapped_heading(line, last_heading):
            current["title"] += " " + line["text"]
            current["heading"] = current["title"]
            last_heading = line
        elif is_heading or current is None:
            current = {
                "heading": line["text"],
                "title": line["text"],
                "fault_code": None,
                "fault_type": None,
                "start": line["page"],
                "body": [],
            }
            sections.append(current)
            last_heading = line if is_heading else None
        else:
            current["body"].append(line)
    return sections


def fault_type_from_header(header, manual):
    """'Fault' or 'Alarm', from the manual settings or the table header."""
    if manual.get("fault_type"):
        return manual["fault_type"]
    words = " ".join(header).upper()
    for word in ("FAULT", "ALARM", "WARNING"):
        if word in words:
            return word.title()
    return "Fault"


def fault_sections(fault_tables, manual):
    """One section per fault code.

    A row whose first cell is a fault code starts a new fault.
    A row with an empty first cell adds another cause/action to the
    current fault, even when that row is on the next page.
    """
    sections = []
    current = None
    for page_number, rows in fault_tables:
        header = rows[0]
        fault_type = fault_type_from_header(header, manual)
        for row in rows[1:]:
            # The code is at the start of the first cell. Anything after it,
            # like a footnote mark ("2013 1)"), is ignored.
            match = re.match(rf"({manual['code_pattern']})\b", row[0])
            if match:
                code = match.group(1)
                name = next((cell for cell in row[1:] if cell), "")
                current = {
                    "heading": None,  # filled in later
                    "title": f"{fault_type} {code}: {name}",
                    "fault_code": code,
                    "fault_type": fault_type,
                    "start": page_number,
                    "body": [],
                }
                sections.append(current)
            if current is None:
                continue
            # Write each row as "COLUMN: value", skipping the code column.
            # An "X" in a yes/no column becomes "yes".
            parts = []
            for column, cell in zip(header[1:], row[1:]):
                if cell:
                    value = "yes" if cell == "X" else cell
                    parts.append(f"{column}: {value}")
            if parts:
                current["body"].append({"text": " | ".join(parts), "page": page_number})
    return sections


def split_long_line(line):
    """Cut one very long line (a big table row) into pieces at spaces."""
    pieces, piece = [], ""
    for word in line["text"].split(" "):
        if piece and len(piece) + len(word) > MAX_CHARS:
            pieces.append({**line, "text": piece})
            piece = ""
        piece = f"{piece} {word}" if piece else word
    pieces.append({**line, "text": piece})
    return pieces


def cut_into_parts(section):
    """Break a long section into pieces, keeping the right pages on each."""
    parts = []
    text, first_page, last_page = "", section["start"], section["start"]
    body = [piece for line in section["body"] for piece in split_long_line(line)]
    for line in body:
        if text and len(text) + len(line["text"]) > MAX_CHARS:
            parts.append((text, first_page, last_page))
            text, first_page = "", line["page"]
        text += line["text"] + "\n"
        last_page = line["page"]
    if text:
        parts.append((text, first_page, last_page))
    return parts


def chapter_finder(pdf, chapter_level):
    """Make a function that gives the chapter name for a page number.

    Uses the PDF's bookmarks (the clickable table of contents).
    chapter_level says which bookmark level holds the chapters.
    """
    toc = pdf.get_toc()
    chapters = [(page, clean(title)) for level, title, page in toc if level == chapter_level]

    def chapter_for(page_number):
        name = ""
        for start, title in chapters:
            if start <= page_number:
                name = title
        return name

    return chapter_for


def process_manual(pdf_path, manual):
    all_lines, all_fault_tables = [], []
    with pymupdf.open(pdf_path) as pdf:
        chapter_for = chapter_finder(pdf, manual.get("chapter_level", 1))
        # Skip the cover, table of contents and index: they only list titles.
        first, last = manual.get("content_pages", [1, len(pdf)])
        for page_number in range(first, last + 1):
            page = pdf[page_number - 1]
            lines, fault_tables = read_page(page, page_number, manual)
            all_lines.extend(lines)
            all_fault_tables.extend((page_number, rows) for rows in fault_tables)

    texts = text_sections(all_lines)
    faults = fault_sections(all_fault_tables, manual)

    # Give each fault the chapter heading that comes just before it.
    for fault in faults:
        before = [t for t in texts if t["start"] <= fault["start"]]
        fault["heading"] = before[-1]["heading"] if before else ""

    records = []
    for section in faults + texts:
        title = section["title"].lstrip("•- ")
        chapter = chapter_for(section["start"])
        for text, first_page, last_page in cut_into_parts(section):
            records.append({
                "manual": manual["name"],
                "chapter": chapter,
                "heading": section["heading"],
                "title": title,
                "fault_code": section["fault_code"],
                "fault_type": section["fault_type"],
                "page_start": first_page,  # page number in the PDF viewer
                "page_end": last_page,
                # Chapter and title go in the text too, so search can use them.
                "text": f"{chapter} > {title}\n{text}" if chapter else f"{title}\n{text}",
            })
    return records


def main():
    manuals = json.loads((ROOT / "manuals.json").read_text(encoding="utf-8"))
    records = []
    for manual in manuals:
        path = MANUAL_DIR / manual["file"]
        if not path.exists():
            print(f"SKIPPED (file not found): {path}")
            continue
        new = process_manual(path, manual)
        codes = {r["fault_code"] for r in new if r["fault_code"]}
        print(f"{manual['name']}: {len(new)} sections, {len(codes)} fault codes")
        records.extend(new)

    if not records:
        print("No sections made. Put the PDFs in data/manuals/ first.")
        return

    for number, record in enumerate(records, start=1):
        record["id"] = number
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    with OUTPUT.open("w", encoding="utf-8") as file:
        for record in records:
            file.write(json.dumps(record, ensure_ascii=False) + "\n")
    print(f"Saved {len(records)} sections to {OUTPUT}")


if __name__ == "__main__":
    main()
