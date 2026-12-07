
import json
import shutil
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor, as_completed
from huggingface_hub import hf_hub_download

ROOT = Path(
    r"D:\TechGlobal_Major\AI-Traffic-Flow-Optimization\dataset\BMD45"
)

REPO_ID = "iisc-aim/BMD-45"

SPLITS = {
    "train": ROOT / "selection" / "train_selected.json",
    "val": ROOT / "selection" / "val_selected.json",
}

def download_image(item, split):
    filename = item["file_name"]
    destination = ROOT / "images" / split / Path(filename).name

    if destination.exists() and destination.stat().st_size > 0:
        return "skipped"

    source_folder = (
        "BMD-45-Train" if split == "train" else "BMD-45-Val"
    )
    repo_filename = f"{source_folder}/{filename}"

    cached_path = hf_hub_download(
        repo_id=REPO_ID,
        repo_type="dataset",
        filename=repo_filename
    )

    destination.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(cached_path, destination)

    return "downloaded"

def process_split(split, manifest_path):
    with open(manifest_path, "r", encoding="utf-8") as f:
        manifest = json.load(f)

    items = manifest["images"]
    print(f"\nStarting {split}: {len(items)} images")

    downloaded = 0
    skipped = 0
    failed = []

    with ThreadPoolExecutor(max_workers=4) as executor:
        futures = {
            executor.submit(download_image, item, split): item["file_name"]
            for item in items
        }

        for index, future in enumerate(as_completed(futures), start=1):
            filename = futures[future]

            try:
                result = future.result()
                if result == "downloaded":
                    downloaded += 1
                else:
                    skipped += 1
            except Exception as error:
                failed.append((filename, str(error)))

            if index % 50 == 0 or index == len(items):
                print(
                    f"{split}: {index}/{len(items)} processed | "
                    f"Downloaded: {downloaded} | "
                    f"Skipped: {skipped} | "
                    f"Failed: {len(failed)}"
                )

    print(f"\n{split.upper()} COMPLETE")
    print("Downloaded:", downloaded)
    print("Already present:", skipped)
    print("Failed:", len(failed))

    if failed:
        with open(ROOT / f"{split}_download_errors.txt", "w", encoding="utf-8") as f:
            for filename, error in failed:
                f.write(f"{filename}: {error}\n")

    return len(failed)

total_failed = 0

for split, manifest_path in SPLITS.items():
    total_failed += process_split(split, manifest_path)

print("\n========== DOWNLOAD SUMMARY ==========")
print("Total selected:", 3500)
print("Total failures:", total_failed)
print("Image folders:", ROOT / "images")
