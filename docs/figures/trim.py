"""裁掉示意图四周的空白边距，避免插入 Word 后出现大片留白。"""
from pathlib import Path

from PIL import Image, ImageChops

FIG_DIR = Path(__file__).resolve().parent
TARGETS = [
    "fig3-1-architecture.png",
    "fig3-2-pipeline.png",
    "fig3-3-schema.png",
    "fig4-1-qa-flow.png",
    "fig4-2-health-flow.png",
]
MARGIN = 20


def trim(path: Path) -> None:
    image = Image.open(path)
    if image.mode in ("RGBA", "LA"):
        background = Image.new("RGB", image.size, "white")
        background.paste(image, mask=image.split()[-1])
        image = background
    else:
        image = image.convert("RGB")
    diff = ImageChops.difference(image, Image.new("RGB", image.size, "white"))
    bbox = diff.getbbox()
    if not bbox:
        print(f"  {path.name}: 全白，跳过")
        return
    left = max(0, bbox[0] - MARGIN)
    top = max(0, bbox[1] - MARGIN)
    right = min(image.width, bbox[2] + MARGIN)
    bottom = min(image.height, bbox[3] + MARGIN)
    cropped = image.crop((left, top, right, bottom))
    cropped.save(path)
    print(f"  {path.name}: {image.width}x{image.height} -> {cropped.width}x{cropped.height}")


def main():
    for name in TARGETS:
        path = FIG_DIR / name
        if path.exists():
            trim(path)
    print("done")


if __name__ == "__main__":
    main()
