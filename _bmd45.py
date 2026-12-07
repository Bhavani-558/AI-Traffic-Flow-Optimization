
import json
import random
import math
from pathlib import Path
from collections import defaultdict, Counter

# Windows project paths
BASE = Path(
    r"D:\TechGlobal_Major\AI-Traffic-Flow-Optimization\dataset\BMD45\annotations"
)

OUTPUT = Path(
    r"D:\TechGlobal_Major\AI-Traffic-Flow-Optimization\dataset\BMD45\selection"
)
OUTPUT.mkdir(parents=True, exist_ok=True)

SIZES = {"Train": 3000, "Val": 500}
SEED = 42

def select_images(split, sample_size):
    path = BASE / (
        f"{split.lower()}_annotations.coco.json"
    )

    with open(path, "r", encoding="utf-8") as f:
        coco = json.load(f)

    rng = random.Random(SEED)

    images = {img["id"]: img for img in coco["images"]}
    image_classes = defaultdict(set)
    class_images = defaultdict(list)

    for ann in coco["annotations"]:
        image_id = ann["image_id"]
        class_id = ann["category_id"]
        image_classes[image_id].add(class_id)

    for image_id, classes in image_classes.items():
        for class_id in classes:
            class_images[class_id].append(image_id)

    for ids in class_images.values():
        rng.shuffle(ids)

    fraction = sample_size / len(images)

    targets = {
        cid: min(
            len(ids),
            math.ceil(len(ids) * fraction * 1.10)
        )
        for cid, ids in class_images.items()
    }

    selected = set()
    selected_counts = Counter()
    positions = Counter()

    class_order = sorted(
        class_images,
        key=lambda cid: len(class_images[cid])
    )

    while len(selected) < sample_size:
        progress = False

        for cid in class_order:
            if len(selected) >= sample_size:
                break

            if selected_counts[cid] >= targets[cid]:
                continue

            ids = class_images[cid]

            while positions[cid] < len(ids):
                image_id = ids[positions[cid]]
                positions[cid] += 1

                if image_id not in selected:
                    selected.add(image_id)

                    for other_class in image_classes[image_id]:
                        selected_counts[other_class] += 1

                    progress = True
                    break

        if not progress:
            break

    remaining = list(set(images) - selected)
    rng.shuffle(remaining)

    for image_id in remaining:
        if len(selected) >= sample_size:
            break
        selected.add(image_id)

    selected_images = [images[i] for i in selected]

    manifest = {
        "split": split.lower(),
        "seed": SEED,
        "selected_image_count": len(selected_images),
        "images": selected_images
    }

    output_path = OUTPUT / f"{split.lower()}_selected.json"

    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(manifest, f)

    final_counts = Counter()

    for image_id in selected:
        for cid in image_classes[image_id]:
            final_counts[cid] += 1

    print(f"\n========== {split.upper()} SELECTION ==========")
    print("Selected images:", len(selected))
    print("Manifest:", output_path)

    for category in coco["categories"]:
        cid = category["id"]
        print(
            f"{category['name']:<20}",
            "Images:", final_counts[cid]
        )

    assert len(selected) == sample_size

    return len(selected)


for split, size in SIZES.items():
    select_images(split, size)

print("\nSELECTION MANIFESTS CREATED")
