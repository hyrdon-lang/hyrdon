"""Сборка короткого вертикального эдита про Hyrdon.

Кадры рисуются PIL, монтаж синхронизирован с битом трека (114.8 BPM),
сборка и звук — ffmpeg. Результат: C:\\hyrdon\\asset\\hyrdon-edit.mp4
"""

import math
import random
import subprocess
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

FFMPEG = r"C:\Users\radae\AppData\Local\Programs\MultiTool\resources\memento\ffmpeg.exe"
TRACK = r"C:\hyrdon\asset\DJ_ZUP_RAIii_-_ne_slyshu_82420405.mp3"
OUT = Path(r"C:\hyrdon\asset\hyrdon-edit.mp4")
FRAMES = Path(r"C:\Users\radae\AppData\Local\Temp\gigatool\editframes")

W, H = 1080, 1920
FPS = 30
BPM = 114.8
BEAT = 60.0 / BPM
START = 16.15
DURATION = 20.0

SCENES = [
    ("HYRDON", "язык программирования", (18, 18, 24), (255, 60, 110)),
    ("3.4x", "быстрее Python", (12, 16, 30), (80, 220, 255)),
    ("RUST", "внутри", (24, 12, 20), (255, 190, 60)),
    ('печать("привет")', "код по-русски", (10, 22, 18), (110, 255, 170)),
    ("если сумма > 1000", "{ печать(итог) }", (22, 14, 30), (200, 120, 255)),
    ("248", "функций в библиотеке", (26, 20, 10), (255, 220, 120)),
    ("для товар в товары", "циклы как в C", (10, 18, 26), (90, 180, 255)),
    ("HYRDON", "hyrdon run", (16, 16, 16), (255, 255, 255)),
]


def font(size):
    for name in ("impact.ttf", "arialbd.ttf", "segoeuib.ttf"):
        path = Path(r"C:\Windows\Fonts") / name
        if path.exists():
            return ImageFont.truetype(str(path), size)
    return ImageFont.load_default()


def gradient(size, base, accent):
    w, h = size
    top = np.array(base, dtype=np.float32)
    bottom = np.array(accent, dtype=np.float32) * 0.25 + top
    ramp = np.linspace(0, 1, h, dtype=np.float32)[:, None, None]
    field = top[None, None, :] * (1 - ramp) + bottom[None, None, :] * ramp
    field = np.repeat(field, w, axis=1)
    glow = np.linspace(1.25, 0.55, h, dtype=np.float32)[:, None, None]
    return Image.fromarray(np.clip(field * glow, 0, 255).astype(np.uint8))


def scene_image(title, subtitle, base, accent):
    image = gradient((W, H), base, accent)
    draw = ImageDraw.Draw(image, "RGBA")

    for index in range(28):
        y = int(H * index / 28)
        draw.line([(0, y), (W, y)], fill=(255, 255, 255, 8), width=1)

    draw.rectangle([70, H // 2 - 300, 84, H // 2 + 300], fill=accent + (255,))

    main = font(150 if len(title) > 10 else 260)
    small = font(58)
    box = draw.textbbox((0, 0), title, font=main)
    text_w = box[2] - box[0]
    while text_w > W - 200 and main.size > 60:
        main = font(main.size - 10)
        box = draw.textbbox((0, 0), title, font=main)
        text_w = box[2] - box[0]

    x = (W - text_w) // 2
    y = H // 3
    for offset in (10, 6, 3):
        draw.text((x + offset, y + offset), title, font=main, fill=(0, 0, 0, 120))
    draw.text((x, y), title, font=main, fill=(255, 255, 255))
    draw.text((x, y), title, font=main, fill=accent + (70,))

    sub_box = draw.textbbox((0, 0), subtitle, font=small)
    draw.text(((W - (sub_box[2] - sub_box[0])) // 2, y + main.size + 60), subtitle, font=small, fill=accent + (255,))

    draw.text((70, H - 150), "HYRDON", font=font(44), fill=(255, 255, 255, 90))
    return image


def vignette():
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    dx = (xx - W / 2) / (W / 2)
    dy = (yy - H / 2) / (H / 2)
    mask = np.clip(1.25 - 0.75 * (dx * dx + dy * dy), 0.25, 1.0)
    return mask[:, :, None]


def grain_bank(count=6):
    rng = np.random.default_rng(7)
    return [
        Image.fromarray((rng.normal(128, 26, (H, W)).clip(0, 255)).astype(np.uint8))
        for _ in range(count)
    ]


def main():
    FRAMES.mkdir(parents=True, exist_ok=True)
    for old in FRAMES.glob("*.png"):
        old.unlink()

    bases = [scene_image(t, s, b, a) for t, s, b, a in SCENES]
    mask = vignette()
    grains = grain_bank()

    cut_beats = [0]
    beat = 0
    while beat * BEAT < DURATION:
        beat += 2 if (beat // 2) % 3 else 1
        cut_beats.append(beat)

    total = int(DURATION * FPS)
    rng = random.Random(3)

    for frame in range(total):
        time = frame / FPS
        beat_now = time / BEAT
        scene_index = 0
        for index, start_beat in enumerate(cut_beats):
            if beat_now >= start_beat:
                scene_index = index
        scene = bases[scene_index % len(bases)]

        since_cut = (beat_now - cut_beats[scene_index]) * BEAT
        zoom = 1.0 + 0.06 * since_cut + 0.02 * math.sin(since_cut * 9)
        punch = max(0.0, 1.0 - since_cut / 0.07)
        zoom += 0.08 * punch

        crop_w = int(W / zoom)
        crop_h = int(H / zoom)
        shake_x = int(18 * punch * rng.uniform(-1, 1))
        shake_y = int(26 * punch * rng.uniform(-1, 1))
        left = max(0, min(W - crop_w, (W - crop_w) // 2 + shake_x))
        top = max(0, min(H - crop_h, (H - crop_h) // 2 + shake_y))
        piece = scene.crop((left, top, left + crop_w, top + crop_h)).resize((W, H), Image.BILINEAR)

        array = np.asarray(piece).astype(np.float32)
        array *= mask
        array = np.clip(array, 0, 255)
        piece = Image.fromarray(array.astype(np.uint8))

        piece = Image.blend(piece, grains[frame % len(grains)].convert("RGB"), 0.07)

        interval = time - cut_beats[scene_index] * BEAT
        if interval < 0.05:
            piece = Image.blend(piece, Image.new("RGB", (W, H), (255, 255, 255)), 0.55 * (1 - interval / 0.05))
        elif abs(beat_now - round(beat_now)) < 0.05:
            piece = Image.blend(piece, Image.new("RGB", (W, H), (255, 255, 255)), 0.12)

        if int(time * 2) % 37 == 0 and interval < 0.04:
            piece = Image.eval(piece, lambda value: 255 - value)

        piece.save(FRAMES / f"frame_{frame:04d}.png")

    command = [
        FFMPEG, "-hide_banner", "-loglevel", "error", "-y",
        "-framerate", str(FPS), "-i", str(FRAMES / "frame_%04d.png"),
        "-ss", str(START), "-t", str(DURATION), "-i", TRACK,
        "-map", "0:v", "-map", "1:a",
        "-c:v", "libx264", "-preset", "medium", "-crf", "20", "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "192k", "-shortest", str(OUT),
    ]
    subprocess.run(command, check=True)
    print("готово:", OUT, OUT.stat().st_size // 1024, "КБ")


if __name__ == "__main__":
    main()
