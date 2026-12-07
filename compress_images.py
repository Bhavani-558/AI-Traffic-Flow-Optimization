
from pathlib import Path
from PIL import Image

BASE = Path("dataset/BMD45")
OUTPUT = BASE / "compressed"

folders = ["train", "val"]

for folder in folders:
    source_dir = BASE / "images" / folder
    output_dir = OUTPUT / "images" / folder
    output_dir.mkdir(parents=True, exist_ok=True)

    png_files = list(source_dir.glob("*.png"))

    print(f"\nProcessing {folder}: {len(png_files)} images")

    for index, image_path in enumerate(png_files, start=1):
        output_path = output_dir / f"{image_path.stem}.jpg"

        with Image.open(image_path) as img:
            img.convert("RGB").save(
                output_path,
                format="JPEG",
                quality=85,
                optimize=True
            )

        if index % 250 == 0:
            print(f"Processed {index}/{len(png_files)}")

    print(f"Completed {folder}")

print("\nIMAGE COMPRESSION COMPLETED")
