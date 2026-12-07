
import json
from pathlib import Path
from collections import Counter

ROOT = Path(
    r"D:\TechGlobal_Major\AI-Traffic-Flow-Optimization\dataset\BMD45"
)

SPLITS = {
    "train": "train_annotations.coco.json",
    "val": "val_annotations.coco.json"
}

def convert_split(split, annotation_file):
    annotation_path = ROOT / "annotations" / annotation_file
    image_dir = ROOT / "images" / split
    label_dir = ROOT / "labels" / split

    label_dir.mkdir(parents=True, exist_ok=True)

    with open(annotation_path, "r", encoding="utf-8") as f:
        coco = json.load(f)

    selected_path = ROOT / "selection" / f"{split}_selected.json"
    with open(selected_path, "r", encoding="utf-8") as f:
        selected = json.load(f)

    selected_ids = {
        image["id"]: image for image in selected["images"]
    }

    image_id_to_name = {
        image["id"]: Path(image["file_name"]).name
        for image in selected["images"]
    }

    category_ids = sorted(
        category["id"] for category in coco["categories"]
    )

    class_mapping = {
        category_id: index
        for index, category_id in enumerate(category_ids)
    }

    annotations_by_image = {}
    for ann in coco["annotations"]:
        image_id = ann["image_id"]
        if image_id in selected_ids:
            annotations_by_image.setdefault(image_id, []).append(ann)

    box_count = 0
    invalid_count = 0
    empty_count = 0

    for image_id, image in selected_ids.items():
        filename = image_id_to_name[image_id]
        image_path = image_dir / filename
        label_path = label_dir / f"{Path(filename).stem}.txt"

        if not image_path.exists():
            print("MISSING IMAGE:", image_path)
            invalid_count += 1
            continue

        width = image["width"]
        height = image["height"]
        lines = []

        for ann in annotations_by_image.get(image_id, []):
            x, y, w, h = ann["bbox"]
            category_id = ann["category_id"]

            if (
                category_id not in class_mapping
                or width <= 0 or height <= 0
                or w <= 0 or h <= 0
                or x < 0 or y < 0
                or x + w > width + 1
                or y + h > height + 1
            ):
                invalid_count += 1
                continue

            class_id = class_mapping[category_id]

            x_center = (x + w / 2) / width
            y_center = (y + h / 2) / height
            box_width = w / width
            box_height = h / height

            if not all(
                0 <= value <= 1
                for value in (
                    x_center, y_center, box_width, box_height
                )
            ):
                invalid_count += 1
                continue

            lines.append(
                f"{class_id} {x_center:.6f} {y_center:.6f} "
                f"{box_width:.6f} {box_height:.6f}"
            )
            box_count += 1

        with open(label_path, "w", encoding="utf-8") as f:
            f.write("\n".join(lines))

        if not lines:
            empty_count += 1

    print(f"\n========== {split.upper()} CONVERSION ==========")
    print("Selected images:", len(selected_ids))
    print("Labels created:", len(list(label_dir.glob("*.txt"))))
    print("Bounding boxes:", box_count)
    print("Empty labels:", empty_count)
    print("Invalid/missing:", invalid_count)

    return invalid_count, box_count


total_invalid = 0
total_boxes = 0

for split, annotation_file in SPLITS.items():
    invalid, boxes = convert_split(split, annotation_file)
    total_invalid += invalid
    total_boxes += boxes

print("\n========== FINAL SUMMARY ==========")
print("Total bounding boxes:", total_boxes)
print("Total invalid/missing:", total_invalid)

if total_invalid == 0:
    print("CONVERSION COMPLETED SUCCESSFULLY")
else:
    print("CHECK ERRORS BEFORE TRAINING")
