"""train_staged.py - staged YOLOv11-n CPU training script

Runs a single YOLOv11-n training stage on CPU with the provided dataset.
The script:
- Validates stage name and positive epoch count.
- Sets a local writable YOLO config directory via YOLO_CONFIG_DIR before importing Ultralytics.
- Lets Ultralytics create the experiment folder (project=results_root, name=unique_name, exist_ok=False).
- Checks that weights/best.pt and weights/last.pt exist after training.
- Extracts validation metrics from the results CSV, normalises column names, and writes a concise JSON summary (validation_summary.json) with the corrected `map50_95` key.

Usage (run from the project root after activating the virtual environment):
    python scripts\\train_staged.py <stage_name> <epochs>
"""

# Configure a writable local YOLO config directory (must be set before importing ultralytics)
import os
config_dir = os.path.join(os.getcwd(), "yolo_config")
os.makedirs(config_dir, exist_ok=True)
os.environ["YOLO_CONFIG_DIR"] = config_dir

import sys
import time
import json
import re
from ultralytics import YOLO

def get_unique_name(base_dir: str, desired_name: str) -> str:
    """Return a folder name that does not already exist under *base_dir*.
    Ultralytics will create the folder, so we only need a name that is free.
    """
    existing = set(os.listdir(base_dir))
    if desired_name not in existing:
        return desired_name
    i = 2
    while True:
        candidate = f"{desired_name}_{i}"
        if candidate not in existing:
            return candidate
        i += 1

def validate_stage_name(name: str) -> bool:
    """Stage name may contain only letters, numbers, hyphens or underscores.
    It must not contain '/', '\\', or path‑traversal components.
    """
    if re.fullmatch(r"[A-Za-z0-9_-]+", name) is None:
        return False
    if any(ch in name for ch in ("/", "\\")):
        return False
    if ".." in name:
        return False
    return True

def extract_validation_metrics(csv_path: str):
    """Read Ultralytics CSV and return a dict with the required metric names.
    Column names are stripped of surrounding whitespace before lookup.
    """
    try:
        import csv
        with open(csv_path, newline='') as f:
            reader = csv.DictReader(f)
            rows = list(reader)
            if not rows:
                return None
            # Normalise column names and values by stripping whitespace
            last = {key.strip(): (value.strip() if value else value) for key, value in rows[-1].items()}
            def to_float(v):
                try:
                    return float(v)
                except Exception:
                    return v
            metrics = {
                "precision":   to_float(last.get("metrics/precision(B)")),
                "recall":      to_float(last.get("metrics/recall(B)")),
                "map50":        to_float(last.get("metrics/mAP50(B)")),
                "map50_95":    to_float(last.get("metrics/mAP50-95(B)")),
                "box_loss":    to_float(last.get("train/box_loss")),
                "cls_loss":    to_float(last.get("train/cls_loss")),
                "dfl_loss":    to_float(last.get("train/dfl_loss")),
                "epoch":       int(last.get("epoch") or -1),
            }
            return metrics
    except Exception as e:
        print(f"⚠️ Could not extract validation metrics: {e}")
        return None

def main():
    import argparse

    parser = argparse.ArgumentParser(description='Stage‑wise YOLOv11‑n training')
    parser.add_argument('stage_name', help='Name of the stage (used as experiment folder)')
    parser.add_argument('epochs', type=int, help='Total number of epochs for this stage')
    parser.add_argument('--resume', action='store_true', help='Resume training from the existing checkpoint (last.pt)')
    args = parser.parse_args()

    stage_name = args.stage_name
    if not validate_stage_name(stage_name):
        print("❌ Invalid stage_name. Use only letters, numbers, '_' or '-'.")
        sys.exit(1)

    epochs = args.epochs
    if epochs <= 0:
        print("❌ epochs must be a positive integer.")
        sys.exit(1)


    # ---------- paths ----------
    project_root = os.path.abspath(os.path.curdir)
    results_root = os.path.join(project_root, "results", "yolo_training")
    os.makedirs(results_root, exist_ok=True)   # only the parent folder

    # Choose a unique folder name; Ultralytics will create the folder.
    unique_name = stage_name if args.resume else get_unique_name(results_root, stage_name)

    print(f"🚀 Starting training stage '{stage_name}' (epochs={epochs})")
    print(f"   Ultralytics will create folder: {os.path.join(results_root, unique_name)}")
    start_time = time.time()

    # ---------- training ----------
    try:
        if args.resume:
            checkpoint_path = os.path.join(results_root, stage_name, "weights", "last.pt")
            model = YOLO(checkpoint_path)
        else:
            model = YOLO("yolo11n.pt")
        model.train(
            data="config/vehicle_dataset.yaml",
            epochs=epochs,
            imgsz=416,
            batch=4,
            workers=0,
            device="cpu",
            project=results_root,
            name=unique_name,
            patience=10,
            save=True,
            exist_ok=False,  # never overwrite an existing run
            resume=args.resume,
        )
    except Exception as e:
        print(f"❌ Training failed: {e}")
        sys.exit(1)

    elapsed_min = (time.time() - start_time) / 60
    print(f"✅ Training finished in {elapsed_min:.2f} minutes")

    # ---------- verify checkpoints ----------
    weights_dir = os.path.join(results_root, unique_name, "weights")
    best_pt = os.path.join(weights_dir, "best.pt")
    last_pt = os.path.join(weights_dir, "last.pt")
    if os.path.isfile(best_pt) and os.path.isfile(last_pt):
        print("🔑 Checkpoints found:")
        print(f"   best.pt → {best_pt}")
        print(f"   last.pt → {last_pt}")
    else:
        print("⚠️ Expected checkpoint files not found in the weights folder.")
        sys.exit(1)

    # ---------- extract & save metrics ----------
    csv_path = os.path.join(results_root, unique_name, "results.csv")
    metrics = extract_validation_metrics(csv_path)
    if metrics:
        print("📊 Validation metrics (last epoch):")
        for k, v in metrics.items():
            if k != "epoch":
                print(f"   {k}: {v}")
        summary = {
            "training_time_min": round(elapsed_min, 2),
            "metrics": {
                "precision": metrics["precision"],
                "recall":    metrics["recall"],
                "map50":     metrics["map5"],
                "map50_95":  metrics["map50_95"],
                "box_loss":  metrics["box_loss"],
                "cls_loss":  metrics["cls_loss"],
                "dfl_loss":  metrics["dfl_loss"],
                "epoch":     metrics["epoch"],
            },
        }
        summary_path = os.path.join(results_root, unique_name, "validation_summary.json")
        with open(summary_path, "w") as jf:
            json.dump(summary, jf, indent=2)
        print(f"💾 Summary written to {summary_path}")
    else:
        print("⚠️ Could not extract validation metrics from CSV.")
        sys.exit(1)

if __name__ == "__main__":
    main()
