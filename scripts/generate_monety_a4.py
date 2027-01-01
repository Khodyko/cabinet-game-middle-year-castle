#!/usr/bin/env python3
"""
Генерация четырёх листов A4 с номинальными жетонами для игры «Лорд Винсент».
Источник данных: артефакты_печать/monety_kolichestva.yaml
"""

from __future__ import annotations

import math
import sys
from pathlib import Path
from typing import Any

import yaml
from PIL import Image, ImageDraw, ImageFont

DPI = 300
MM_TO_PX = DPI / 25.4
A4_WIDTH_MM = 210
A4_HEIGHT_MM = 297
MARGIN_MM = 12
COIN_GAP_MM = 5
SECTION_GAP_MM = 8

PROJECT_ROOT = Path(__file__).resolve().parents[1]
CONFIG_PATH = PROJECT_ROOT / "артефакты_печать" / "monety_kolichestva.yaml"
OUTPUT_DIR = PROJECT_ROOT / "артефакты_печать"


def mm_to_px(mm: float) -> int:
    """Переводит миллиметры в пиксели при текущем DPI."""
    return int(round(mm * MM_TO_PX))


def load_config() -> dict[str, Any]:
    """Загружает YAML с тиражами и метаданными листов."""
    with CONFIG_PATH.open(encoding="utf-8") as handle:
        return yaml.safe_load(handle)


def load_font(size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    """Подбирает шрифт с кириллицей для подписей."""
    candidates = [
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/usr/share/fonts/TTF/DejaVuSans-Bold.ttf",
    ]
    for path in candidates:
        if Path(path).is_file():
            return ImageFont.truetype(path, size=size)
    return ImageFont.load_default()


def draw_dashed_circle(
    draw: ImageDraw.ImageDraw,
    center_x: float,
    center_y: float,
    radius: float,
    outline: tuple[int, int, int] = (100, 100, 100),
    width: int = 2,
    dash_deg: float = 12.0,
    gap_deg: float = 8.0,
) -> None:
    """Рисует пунктир по окружности (линия нарезки)."""
    angle = 0.0
    while angle < 360.0:
        start = math.radians(angle)
        end = math.radians(min(angle + dash_deg, 360.0))
        bbox = [
            center_x - radius,
            center_y - radius,
            center_x + radius,
            center_y + radius,
        ]
        draw.arc(bbox, start=math.degrees(start), end=math.degrees(end), fill=outline, width=width)
        angle += dash_deg + gap_deg


def make_coin_image(
    source: Image.Image,
    denomination: int,
    diameter_px: int,
    label_font: ImageFont.FreeTypeFont | ImageFont.ImageFont,
) -> Image.Image:
    """Собирает круглую монету с номиналом по центру."""
    src = source.convert("RGBA")
    src = src.resize((diameter_px, diameter_px), Image.Resampling.LANCZOS)
    mask = Image.new("L", (diameter_px, diameter_px), 0)
    mask_draw = ImageDraw.Draw(mask)
    mask_draw.ellipse((0, 0, diameter_px - 1, diameter_px - 1), fill=255)
    coin = Image.new("RGBA", (diameter_px, diameter_px), (255, 255, 255, 0))
    coin.paste(src, (0, 0), mask)

    overlay = Image.new("RGBA", (diameter_px, diameter_px), (0, 0, 0, 0))
    overlay_draw = ImageDraw.Draw(overlay)
    label = str(denomination)
    text_bbox = overlay_draw.textbbox((0, 0), label, font=label_font)
    text_w = text_bbox[2] - text_bbox[0]
    text_h = text_bbox[3] - text_bbox[1]
    text_x = (diameter_px - text_w) // 2
    text_y = (diameter_px - text_h) // 2 - mm_to_px(1)
    for dx, dy in ((-1, 0), (1, 0), (0, -1), (0, 1), (-1, -1), (1, 1)):
        overlay_draw.text(
            (text_x + dx, text_y + dy),
            label,
            font=label_font,
            fill=(20, 20, 20, 255),
        )
    overlay_draw.text((text_x, text_y), label, font=label_font, fill=(255, 248, 220, 255))
    coin = Image.alpha_composite(coin, overlay)
    return coin


def place_coin_on_canvas(
    canvas: Image.Image,
    draw: ImageDraw.ImageDraw,
    coin: Image.Image,
    top_left_x: int,
    top_left_y: int,
) -> None:
    """Вставляет монету и пунктир нарезки."""
    canvas.paste(coin, (top_left_x, top_left_y), coin)
    radius = coin.width / 2
    cx = top_left_x + radius
    cy = top_left_y + radius
    draw_dashed_circle(draw, cx, cy, radius + 1)


def flow_layout(
    canvas: Image.Image,
    draw: ImageDraw.ImageDraw,
    start_y: int,
    metal_key: str,
    denominations: list[int],
    print_counts: dict[str, dict[int, int]],
    diameter_mm: dict[int, float],
    art_cache: dict[str, Image.Image],
    title_font: ImageFont.FreeTypeFont | ImageFont.ImageFont,
    section_font: ImageFont.FreeTypeFont | ImageFont.ImageFont,
    label_fonts: dict[int, ImageFont.FreeTypeFont | ImageFont.ImageFont],
) -> int:
    """
    Размещает блоки номиналов сверху вниз.
    Возвращает Y-координату ниже последней монеты.
    """
    margin_px = mm_to_px(MARGIN_MM)
    max_x = canvas.width - margin_px
    gap_px = mm_to_px(COIN_GAP_MM)
    y_cursor = start_y

    for denom in denominations:
        count = print_counts[metal_key][denom]
        if count <= 0:
            continue
        d_px = mm_to_px(diameter_mm[denom])
        pitch = d_px + gap_px
        section_title = f"Номинал {denom} — {count} шт., Ø {diameter_mm[denom]} мм"
        draw.text((margin_px, y_cursor), section_title, font=section_font, fill=(40, 40, 40))
        y_cursor += section_font.size + mm_to_px(3)

        coins_row: list[Image.Image] = []
        for _ in range(count):
            coins_row.append(
                make_coin_image(art_cache[metal_key], denom, d_px, label_fonts[denom])
            )

        x = margin_px
        y = y_cursor
        row_height = d_px
        for coin in coins_row:
            if x + d_px > max_x:
                x = margin_px
                y += row_height + gap_px
                row_height = d_px
            place_coin_on_canvas(canvas, draw, coin, x, y)
            x += pitch
        y_cursor = y + row_height + mm_to_px(SECTION_GAP_MM)

    return y_cursor


def draw_distribution_memo(
    canvas: Image.Image,
    draw: ImageDraw.ImageDraw,
    start_y: int,
    config: dict[str, Any],
    body_font: ImageFont.FreeTypeFont | ImageFont.ImageFont,
    header_font: ImageFont.FreeTypeFont | ImageFont.ImageFont,
) -> None:
    """Рисует краткую памятку по раздаче внизу листа 4."""
    margin_px = mm_to_px(MARGIN_MM)
    x = margin_px
    y = start_y + mm_to_px(4)
    lines = [
        "Пакеты на старт",
        "Серебро: Графиня 150 = 100+50; Дженифер 25 = 20+5; Кирчег 25 = 20+5;",
        "Винсент 15 = 10+5. Абрам (мастер) 220 = 100+100+20.",
        "Золото: Элиза 70 = 50+20; Мортис 100; Нели 20 = 20.",
        "Остаток мастера после пакетов — см. monety_razdacha.txt",
    ]
    draw.text((x, y), lines[0], font=header_font, fill=(30, 30, 30))
    y += header_font.size + mm_to_px(2)
    for line in lines[1:]:
        draw.text((x, y), line, font=body_font, fill=(50, 50, 50))
        y += body_font.size + mm_to_px(1)


def build_label_fonts(diameter_mm: dict[int, float]) -> dict[int, ImageFont.FreeTypeFont | ImageFont.ImageFont]:
    """Размер цифры номинала пропорционален диаметру монеты."""
    fonts: dict[int, ImageFont.FreeTypeFont | ImageFont.ImageFont] = {}
    for denom, d_mm in diameter_mm.items():
        size = max(14, int(d_mm * MM_TO_PX * 0.22))
        fonts[denom] = load_font(size)
    return fonts


def render_sheet(sheet: dict[str, Any], config: dict[str, Any]) -> Image.Image:
    """Собирает один лист A4 в растровом виде."""
    width_px = mm_to_px(A4_WIDTH_MM)
    height_px = mm_to_px(A4_HEIGHT_MM)
    canvas = Image.new("RGB", (width_px, height_px), (255, 255, 255))
    draw = ImageDraw.Draw(canvas)

    title_font = load_font(mm_to_px(5))
    section_font = load_font(mm_to_px(3.8))
    body_font = load_font(mm_to_px(3.2))
    header_font = load_font(mm_to_px(4))

    margin_px = mm_to_px(MARGIN_MM)
    metal_key = sheet["metal"]
    art_rel = config["art"][metal_key]
    art_path = PROJECT_ROOT / art_rel

    art_cache: dict[str, Image.Image] = {}
    if metal_key not in art_cache:
        art_cache[metal_key] = Image.open(art_path)

    label_fonts = build_label_fonts(config["diameter_mm"])
    diameter_mm = config["diameter_mm"]
    print_counts = config["print_counts"]

    draw.text((margin_px, margin_px), sheet["title"], font=title_font, fill=(20, 20, 20))
    y_start = margin_px + title_font.size + mm_to_px(4)

    y_after = flow_layout(
        canvas,
        draw,
        y_start,
        metal_key,
        sheet["denominations"],
        print_counts,
        diameter_mm,
        art_cache,
        title_font,
        section_font,
        label_fonts,
    )

    if sheet.get("include_distribution_memo"):
        draw_distribution_memo(canvas, draw, y_after, config, body_font, header_font)
    elif metal_key == "silver" and 20 in sheet["denominations"]:
        draw.text(
            (margin_px, min(y_after, height_px - mm_to_px(15))),
            "Пакет Абраму (мастер): 100 + 100 + 20",
            font=section_font,
            fill=(60, 60, 120),
        )

    return canvas


def pack_total(pack: dict[int, int]) -> int:
    """Сумма номиналов в пакете."""
    return sum(denom * qty for denom, qty in pack.items())


def verify_config(config: dict[str, Any]) -> None:
    """Проверяет суммы пакетов и тиража против плана."""
    expected_silver = {
        "Графиня Айронстеп": 150,
        "Дженифер": 25,
        "Кирчег": 25,
        "Лорд Винсент": 15,
    }
    expected_gold = {
        "Леди Элиза": 70,
        "Сэр Мортис": 100,
        "Элизабет Нели": 20,
    }
    for name, expected in expected_silver.items():
        total = pack_total(config["player_packs"]["silver"][name])
        if total != expected:
            raise ValueError(f"Пакет {name}: {total} != {expected}")

    for name, expected in expected_gold.items():
        total = pack_total(config["player_packs"]["gold"][name])
        if total != expected:
            raise ValueError(f"Пакет {name}: {total} != {expected}")

    abram = list(config["master_pack"]["silver"].values())[0]
    if pack_total(abram) != 220:
        raise ValueError("Пакет Абраму должен быть 220")

    for metal in ("silver", "gold"):
        for denom, count in config["print_counts"][metal].items():
            if count < 0:
                raise ValueError(f"Отрицательный тираж {metal} {denom}")

    silver_value = sum(
        int(d) * int(c) for d, c in config["print_counts"]["silver"].items()
    )
    gold_value = sum(int(d) * int(c) for d, c in config["print_counts"]["gold"].items())
    if silver_value < 435 + 50:
        raise ValueError(f"Серебряный тираж {silver_value} меньше 485")
    if gold_value < 190 + 30:
        raise ValueError(f"Золотой тираж {gold_value} меньше 220")

    print(f"Проверка OK: серебро в тираже {silver_value} ед., золото {gold_value} ед.")


def main() -> int:
    """Точка входа: PDF в артефакты_печать/."""
    config = load_config()
    verify_config(config)

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    images: list[Image.Image] = []

    for sheet in config["sheets"]:
        image = render_sheet(sheet, config)
        pdf_path = OUTPUT_DIR / sheet["file"]
        image.save(
            pdf_path,
            "PDF",
            resolution=DPI,
            save_all=False,
        )
        print(f"Записано: {pdf_path}")
        images.append(image)

    return 0


if __name__ == "__main__":
    sys.exit(main())