"""Draws simple fake photos for testing photo input (Phase 6).

They are drawings, not real photos, so they are free to share on GitHub.
Run:  python make_test_photos.py      (writes images to test_photos/)
"""
import random
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

OUT = Path(__file__).parent / "test_photos"


def font(name, size):
    try:
        return ImageFont.truetype(name, size)
    except OSError:
        return ImageFont.load_default(size)


def photo_look(image, angle):
    """Tilt, blur and add noise so it looks a bit like a phone photo."""
    image = image.rotate(angle, expand=True, fillcolor=(90, 90, 95))
    image = image.filter(ImageFilter.GaussianBlur(1.2))
    pixels = image.load()
    for _ in range(image.width * image.height // 25):
        x, y = random.randrange(image.width), random.randrange(image.height)
        r, g, b = pixels[x, y]
        n = random.randint(-25, 25)
        pixels[x, y] = (max(0, min(255, r + n)), max(0, min(255, g + n)), max(0, min(255, b + n)))
    return image


def drive_with_display(lines, label, path, angle):
    image = Image.new("RGB", (900, 700), (150, 150, 155))
    draw = ImageDraw.Draw(image)
    draw.rounded_rectangle((120, 60, 780, 640), 20, fill=(225, 225, 220))   # drive front
    draw.rounded_rectangle((220, 120, 680, 330), 12, fill=(40, 60, 45))     # display
    for n, line in enumerate(lines):
        draw.text((250, 140 + n * 62), line, fill=(170, 255, 170), font=font("consola.ttf", 52))
    for n, key in enumerate(["RESET", "LOC/REM", "START", "STOP"]):       # keypad
        x = 220 + n * 118
        draw.rounded_rectangle((x, 380, x + 100, 440), 8, fill=(70, 70, 75))
        draw.text((x + 12, 398), key, fill="white", font=font("arial.ttf", 18))
    draw.rectangle((220, 500, 680, 590), fill="white", outline="black")    # rating label
    draw.text((235, 515), label, fill="black", font=font("arialbd.ttf", 30))
    draw.text((235, 555), "3~ 380-480 V  50/60 Hz", fill="black", font=font("arial.ttf", 22))
    photo_look(image, angle).save(path, quality=88)


def terminals(path):
    image = Image.new("RGB", (900, 500), (60, 60, 65))
    draw = ImageDraw.Draw(image)
    for n, name in enumerate(["U2", "V2", "W2", "BRK+", "BRK-"]):
        x = 80 + n * 150
        draw.rectangle((x, 150, x + 120, 330), fill=(40, 90, 160))
        draw.ellipse((x + 35, 200, x + 85, 250), fill=(190, 190, 190))
        draw.text((x + 20, 350), name, fill="white", font=font("arialbd.ttf", 36))
    draw.text((80, 60), "MOTOR OUTPUT", fill="white", font=font("arialbd.ttf", 40))
    photo_look(image, -3).save(path, quality=88)


def not_a_drive(path):
    image = Image.new("RGB", (800, 600), (240, 220, 190))
    draw = ImageDraw.Draw(image)
    draw.text((60, 60), "CAFETERIA MENU", fill=(80, 40, 20), font=font("arialbd.ttf", 56))
    for n, item in enumerate(["Coffee ..... 1.50", "Tea ..... 1.20", "Sandwich ..... 4.00"]):
        draw.text((80, 200 + n * 90), item, fill=(60, 40, 20), font=font("arial.ttf", 44))
    photo_look(image, 4).save(path, quality=88)


def main():
    random.seed(1)  # same images every run
    OUT.mkdir(exist_ok=True)
    drive_with_display(["FAULT", "F0004", "SHORT CIRC"], "ABB ACS355-03E-07A3-4",
                       OUT / "abb_fault_0004.jpg", angle=5)
    drive_with_display(["AL 14", "Ground fault"], "Danfoss VLT Micro Drive FC 51",
                       OUT / "danfoss_alarm_14.jpg", angle=-6)
    terminals(OUT / "terminals.jpg")
    not_a_drive(OUT / "not_a_drive.jpg")
    print(f"Wrote 4 test photos to {OUT}")


if __name__ == "__main__":
    main()
