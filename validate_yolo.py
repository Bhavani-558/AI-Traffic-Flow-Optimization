
from pathlib import Path
from collections import Counter

ROOT = Path(
    r"D:\TechGlobal_Major\AI-Traffic-Flow-Optimization\dataset\BMD45"
)

SPLITS = ["train", "val"]

total_images = 0
total_labels = 0
total_boxes = 0
total_invalid = 0
total_missing = 0
total_extra = 0
total_empty = 0
class_counts = Counter()

for split in SPLITS:
    image_dir = ROOT / "images" / split
    label_dir = ROOT / "labels" / split

    images = {
        p.stem for p in image_dir.glob("*.png")
    }

    labels = {
        p.stem for p in label_dir.glob("*.txt")
    }

    missing = images - labels
    extra = labels - images

    invalid = 0
    boxes = 0
    empty = 0
    split_classes = Counter()

    for label_file in label_dir.glob("*.txt"):
        lines = label_file.read_text(
            encoding="utf-8"
        ).strip().splitlines()

        if not lines:
            empty += 1
            continue

        for line_number, line in enumerate(lines, start=1):
            parts = line.split()

            if len(parts) != 5:
                invalid += 1
                print(
                    "INVALID FORMAT:",
                    label_file.name,
                    "line", line_number
                )
                continue

            try:
                class_id = int(parts[0])
                x_center, y_center, width, height = map(
                    float, parts[1:]
                )

                if (
                    class_id < 0 or class_id > 12
                    or not all(
                        0 <= value <= 1
                        for value in (
                            x_center,
                            y_center,
                            width,
                            height
                        )
                    )
                    or width <= 0
                    or height <= 0
                ):
                    invalid += 1
                    print(
                        "INVALID VALUE:",
                        label_file.name,
                        "line", line_number
                    )
                    continue

                boxes += 1
                split_classes[class_id] += 1

            except ValueError:
                invalid += 1
                print(
                    "NON-NUMERIC VALUE:",
                    label_file.name,
                    "line", line_number
                )

    print(f"\n========== {split.upper()} VALIDATION ==========")
    print("Images:", len(images))
    print("Labels:", len(labels))
    print("Missing labels:", len(missing))
    print("Extra labels:", len(extra))
    print("Bounding boxes:", boxes)
    print("Empty labels:", empty)
    print("Invalid annotations:", invalid)

    print("Class counts:", dict(sorted(split_classes.items())))

    total_images += len(images)
    total_labels += len(labels)
    total_boxes += boxes
    total_invalid += invalid
    total_missing += len(missing)
    total_extra += len(extra)
    total_empty += empty
    class_counts.update(split_classes)

print("\n========== FINAL DATASET VALIDATION ==========")
print("Total images:", total_images)
print("Total labels:", total_labels)
print("Total bounding boxes:", total_boxes)
print("Missing labels:", total_missing)
print("Extra labels:", total_extra)
print("Empty labels:", total_empty)
print("Invalid annotations:", total_invalid)
print("Combined class counts:", dict(sorted(class_counts.items())))

if (
    total_images == 3500
    and total_labels == 3500
    and total_boxes == 44187
    and total_missing == 0
    and total_extra == 0
    and total_invalid == 0
    and total_empty == 0
):
    print("\nLABEL VALIDATION PASSED")
else:
    print("\nLABEL VALIDATION FAILED - CHECK THE RESULTS")
