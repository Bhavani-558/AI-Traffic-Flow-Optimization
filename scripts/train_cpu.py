'''train_cpu.py – quick CPU‑friendly YOLOv11‑n training script

This script starts from the pretrained ``yolo11n.pt`` checkpoint and fine‑tunes
the model on the existing ``accident feature`` dataset using the configuration
file ``config/vehicle_dataset.yaml``.

Key settings (chosen for an i5‑1135G7 CPU with 8 GB RAM):
  * ``device='cpu'`` – forces CPU execution.
  * ``imgsz=416`` – image size you already use.
  * ``batch=4`` – fits comfortably in memory.
  * ``workers=0`` – single‑process data loading (low RAM usage).
  * ``epochs=2`` – a minimal test run to verify the pipeline.
  * Results are saved under ``results/quick_test/`` in a sub‑folder named
    ``run1`` (the script will not overwrite an existing run; it will create a new
    folder with a unique suffix if ``run1`` already exists).

To run the script, activate the virtual environment, then execute:
    python scripts/train_cpu.py

''' 

import os
from ultralytics import YOLO
import datetime

def get_unique_run_name(base_dir: str, base_name: str = "run1") -> str:
    """Return a run folder name that does not clash with an existing one.
    If ``base_name`` already exists, appends a numeric suffix.
    """
    run_path = os.path.join(base_dir, base_name)
    if not os.path.isdir(run_path):
        return base_name
    # Find next free numeric suffix
    i = 2
    while True:
        candidate = f"{base_name}_{i}"
        if not os.path.isdir(os.path.join(base_dir, candidate)):
            return candidate
        i += 1

def main():
    # Load the pretrained YOLOv11‑nano model
    model = YOLO("yolo11n.pt")

    # Define where to store results
    results_root = os.path.abspath(os.path.join("results", "quick_test"))
    os.makedirs(results_root, exist_ok=True)
    run_name = get_unique_run_name(results_root, "run1")

    # Start training
    model.train(
        data="config/vehicle_dataset.yaml",  # dataset configuration
        epochs=2,          # minimal test run as requested
        imgsz=416,
        batch=4,
        workers=0,
        device="cpu",
        project=results_root,
        name=run_name,
        patience=5,       # early‑stop if no improvement
        save=True,        # keep checkpoints (last.pt, best.pt)
        exist_ok=False    # do not overwrite an existing run folder
    )

if __name__ == "__main__":
    main()
