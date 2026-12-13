"""Phase 6: read a fault code and part labels from a photo.

The LLM only READS the photo: the code on the display, the drive model on
its label, and any labelled parts. It never gives repair advice here.
What it read becomes a normal question, which the technician checks and
can correct before asking. Repair steps still come only from the manuals.

Run:  python photo.py path/to/photo.jpg
"""
import base64
import io
import json
import re
import sys

from PIL import Image

from answer import model_name, provider

MAX_SIDE = 1600  # shrink big phone photos: faster, and fewer tokens

PHOTO_PROMPT = """This photo was taken by a maintenance technician working on a motor drive (VFD).
Read what is in the photo. Do not guess and do not give repair advice.
- readable: false if the photo does not show a drive, its display, or its labels,
  or if it is too blurry or dark to read.
- display_text: all text and numbers on the drive's display or keypad screen,
  exactly as shown. "" if there is no display.
- fault_code: only the digits of a fault, alarm or warning code on the display,
  without letters (for "F0004" write "0004", for "AL 14" write "14"). "" if none.
- code_type: "fault", "alarm" or "warning" if the display says which, otherwise "".
- drive_model: the brand and model printed on the drive or its label, for example
  "ABB ACS355". "" if you cannot read one.
- parts: names of labelled parts or terminals you can read in the photo, for example
  "terminal U2", "cooling fan", "control panel". Empty if none."""

PHOTO_SCHEMA = {
    "type": "object",
    "properties": {
        "readable": {"type": "boolean"},
        "display_text": {"type": "string"},
        "fault_code": {"type": "string"},
        "code_type": {"type": "string"},
        "drive_model": {"type": "string"},
        "parts": {"type": "array", "items": {"type": "string"}},
    },
    "required": ["readable", "display_text", "fault_code", "code_type", "drive_model", "parts"],
    "additionalProperties": False,
}


def prepare_image(data):
    """Turn any uploaded image into a JPEG no bigger than MAX_SIDE pixels."""
    image = Image.open(io.BytesIO(data))
    image = image.convert("RGB")           # PNG transparency, phone formats...
    image.thumbnail((MAX_SIDE, MAX_SIDE))  # keeps the shape, only ever shrinks
    out = io.BytesIO()
    image.save(out, format="JPEG", quality=90)
    return out.getvalue()


def read_with_gemini(jpeg):
    from google import genai
    from google.genai import types

    client = genai.Client()
    response = client.models.generate_content(
        model=model_name(),
        contents=[types.Part.from_bytes(data=jpeg, mime_type="image/jpeg"), PHOTO_PROMPT],
        config={
            "response_mime_type": "application/json",
            "response_json_schema": PHOTO_SCHEMA,
        },
    )
    return json.loads(response.text) if response.text else None


def read_with_claude(jpeg):
    import anthropic

    client = anthropic.Anthropic()
    response = client.messages.create(
        model=model_name(),
        max_tokens=4000,
        output_config={
            "effort": "low",
            "format": {"type": "json_schema", "schema": PHOTO_SCHEMA},
        },
        messages=[{
            "role": "user",
            "content": [
                {"type": "image", "source": {
                    "type": "base64", "media_type": "image/jpeg",
                    "data": base64.standard_b64encode(jpeg).decode("utf-8"),
                }},
                {"type": "text", "text": PHOTO_PROMPT},
            ],
        }],
    )
    if response.stop_reason == "refusal":
        return None
    text = next((b.text for b in response.content if b.type == "text"), "")
    return json.loads(text) if text else None


def read_photo(data, read=None):
    """Read a photo. Returns a dict like PHOTO_SCHEMA, or None if unreadable.

    `read` can be a fake in tests (it gets the JPEG bytes).
    """
    read = read or (read_with_claude if provider() == "claude" else read_with_gemini)
    reading = read(prepare_image(data))
    if not reading or not reading.get("readable"):
        return None
    # Keep only digits in the code, in case the model added letters anyway.
    reading["fault_code"] = re.sub(r"\D", "", reading.get("fault_code", ""))
    return reading


def photo_question(reading):
    """Turn what was read into a question for the normal answer pipeline."""
    parts = []
    if reading.get("drive_model"):
        parts.append(reading["drive_model"])
    if reading.get("fault_code"):
        parts.append(f"{reading.get('code_type') or 'fault'} {reading['fault_code']}")
    elif reading.get("display_text"):
        parts.append(f"display shows: {reading['display_text']}")
    if reading.get("parts") and not reading.get("fault_code"):
        parts.append("parts: " + ", ".join(reading["parts"]))
    return " ".join(parts)


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    if len(sys.argv) < 2:
        print("Usage: python photo.py path/to/photo.jpg")
        return
    with open(sys.argv[1], "rb") as file:
        reading = read_photo(file.read())
    if reading is None:
        print("Could not read a drive, display or label in this photo.")
        return
    print(json.dumps(reading, indent=2, ensure_ascii=False))
    print(f"\nQuestion to ask: {photo_question(reading)}")


if __name__ == "__main__":
    main()
