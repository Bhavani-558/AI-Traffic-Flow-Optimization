
from pathlib import Path
from PIL import Image

BASE = Path("dataset/BMD45/compressed")
OUTPUT = Path("dataset/BMD45/resized_640")

splits = ["train", "val"]

for split in splits:
    source = BASE / "images" / split
    destination = OUTPUT / "images" / split
    destination.mkdir(parents=True, exist_ok=True)

    images = list(source.glob("*.jpg"))

    print(f"\nProcessing {split}: {len(images)} images")

    for i, image_path in enumerate(images, start=1):
        output_path = destination / image_path.name

        with Image.open(image_path) as img:
            resized = img.resize(
                (640, 360),
                Image.Resampling.LANCZOS
            )
            resized.save(
                output_path,
                format="JPEG",
                quality=80,
                optimize=True
            )

        if i % 250 == 0:
            print(f"Processed {i}/{len(images)}")

    print(f"Completed {split}")

print("\nRESIZING COMPLETED")
