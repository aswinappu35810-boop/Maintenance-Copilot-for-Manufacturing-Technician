"""Checks photo.py with a fake photo reader (no API key needed).

Run:  python test_photo.py
"""
import io

from PIL import Image

from photo import photo_question, prepare_image, read_photo


def png_bytes(width, height):
    out = io.BytesIO()
    Image.new("RGBA", (width, height), (0, 0, 0, 0)).save(out, format="PNG")
    return out.getvalue()


def fake_reader(reply):
    def read(jpeg):
        assert jpeg[:2] == b"\xff\xd8", "the reader must get a JPEG"
        return reply
    return read


def main():
    # Big PNG with transparency -> JPEG, no side longer than 1600 pixels.
    small = Image.open(io.BytesIO(prepare_image(png_bytes(4000, 3000))))
    assert small.format == "JPEG" and max(small.size) == 1600, small.size

    # A readable display: letters are stripped from the code.
    reading = read_photo(png_bytes(100, 100), fake_reader({
        "readable": True, "display_text": "FAULT F0004 SHORT CIRC", "fault_code": "F0004",
        "code_type": "fault", "drive_model": "ABB ACS355", "parts": [],
    }))
    assert reading["fault_code"] == "0004"
    assert photo_question(reading) == "ABB ACS355 fault 0004"

    # No code, only parts: the question lists the parts.
    reading = read_photo(png_bytes(100, 100), fake_reader({
        "readable": True, "display_text": "", "fault_code": "", "code_type": "",
        "drive_model": "", "parts": ["terminal U2", "terminal BRK+"],
    }))
    assert photo_question(reading) == "parts: terminal U2, terminal BRK+"

    # Not a drive: no reading at all.
    assert read_photo(png_bytes(100, 100), fake_reader({
        "readable": False, "display_text": "", "fault_code": "", "code_type": "",
        "drive_model": "", "parts": [],
    })) is None
    print("All checks passed.")


if __name__ == "__main__":
    main()
