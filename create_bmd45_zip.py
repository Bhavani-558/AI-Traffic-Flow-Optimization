
from pathlib import Path
from zipfile import ZipFile, ZIP_STORED

ROOT = Path(__file__).resolve().parent
DATASET = ROOT / "dataset" / "BMD45"
ZIP_PATH = ROOT / "BMD45_YOLO_3500.zip"

folders = [
    "images/train",
    "images/val",
    "labels/train",
    "labels/val",
]

expected = {
    "images/train": 3000,
    "images/val": 500,
    "labels/train": 3000,
    "labels/val": 500,
}

files_to_add = []

for folder in folders:
    folder_path = DATASET / folder
    files = sorted(p for p in folder_path.iterdir() if p.is_file())

    if len(files) != expected[folder]:
        raise RuntimeError(
            f"{folder}: expected {expected[folder]}, found {len(files)}"
        )

    files_to_add.extend(files)
    print(f"{folder}: {len(files)} files verified")

yaml_file = DATASET / "data.yaml"

if not yaml_file.is_file():
    raise FileNotFoundError("data.yaml is missing")

files_to_add.append(yaml_file)

print("\nCreating ZIP. Please wait...")

with ZipFile(ZIP_PATH, "w", compression=ZIP_STORED) as archive:
    for file_path in files_to_add:
        relative_path = file_path.relative_to(DATASET)
        archive_name = Path("BMD45") / relative_path
        archive.write(file_path, archive_name)

print("\nChecking ZIP integrity...")

with ZipFile(ZIP_PATH, "r") as archive:
    bad_file = archive.testzip()
    if bad_file:
        raise RuntimeError(f"ZIP integrity check failed: {bad_file}")

    print("Files inside ZIP:", len(archive.namelist()))

print("\nZIP CREATED AND VERIFIED SUCCESSFULLY")
print("Location:", ZIP_PATH)
print("Size (GB):", round(ZIP_PATH.stat().st_size / (1024**3), 2))
