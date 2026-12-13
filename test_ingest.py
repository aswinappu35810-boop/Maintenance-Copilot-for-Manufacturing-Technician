"""Checks ingest.py on a tiny made-up PDF, so no real manual is needed.

Run:  python test_ingest.py
"""
import tempfile
from pathlib import Path

import pymupdf

from ingest import process_manual

MANUAL = {"name": "Sample Manual", "table_header": "CODE", "code_pattern": r"\d{4}"}

TABLE = [
    ["CODE", "FAULT", "CAUSE", "WHAT TO DO"],
    ["0001", "OVERCURRENT", "Load too high.", "Check motor load."],
    ["", "", "Ramp too short.", "Check acceleration time."],
    ["0002", "DC OVERVOLT", "Supply too high.", "Check input voltage."],
]


def draw_table(page, rows, left=72, top=120, width=110, height=24):
    """Draw a table with cell borders, like the real manuals have."""
    for r, row in enumerate(rows):
        for c, text in enumerate(row):
            x, y = left + c * width, top + r * height
            page.draw_rect(pymupdf.Rect(x, y, x + width, y + height), width=0.8)
            page.insert_text((x + 4, y + 15), text, fontsize=9)


def make_sample_pdf(path):
    pdf = pymupdf.open()
    page = pdf.new_page()
    page.insert_text((72, 100), "Safety", fontsize=18)
    page.insert_text((72, 130), "Sample text: disconnect power before work.", fontsize=10)
    page = pdf.new_page()
    page.insert_text((72, 100), "Fault tracing", fontsize=18)
    draw_table(page, TABLE)
    pdf.save(path)
    pdf.close()


def main():
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "sample.pdf"
        make_sample_pdf(path)
        records = process_manual(path, MANUAL)

    by_code = {r["fault_code"]: r for r in records if r["fault_code"]}
    assert set(by_code) == {"0001", "0002"}, by_code
    first = by_code["0001"]
    assert first["title"] == "Fault 0001: OVERCURRENT", first["title"]
    assert first["page_start"] == 2
    assert "Check acceleration time." in first["text"]   # 2nd row joined in
    assert "input voltage" not in first["text"]          # 0002 kept apart
    assert first["heading"] == "Fault tracing"

    safety = [r for r in records if r["title"] == "Safety"]
    assert safety and "disconnect power" in safety[0]["text"]
    assert safety[0]["page_start"] == 1
    print("All checks passed.")


if __name__ == "__main__":
    main()
