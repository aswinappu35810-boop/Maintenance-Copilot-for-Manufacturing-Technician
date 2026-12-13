"""Print the saved sections for a fault code, to check them against the PDF.

Run:  python show_section.py 0002
"""
import json
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
code = sys.argv[1] if len(sys.argv) > 1 else "0001"
path = Path(__file__).parent / "data" / "sections.jsonl"

found = False
for line in path.open(encoding="utf-8"):
    section = json.loads(line)
    if section["fault_code"] == code:
        found = True
        pages = f"{section['page_start']}-{section['page_end']}"
        print(f"--- {section['manual']}, PDF page {pages}")
        print(section["text"])
if not found:
    print(f"No section has fault code {code}.")
