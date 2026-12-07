# Training Guide – Quick CPU Test

## Overview
This guide explains how to run a **quick, CPU‑only** training test for the
YOLO‑v11‑nano model (`yolo11n.pt`) on the **accident feature** dataset that
already exists in the project:

```
D:\TechGlobal_Major\AI-Traffic-Flow-Optimization\
├─ config\vehicle_dataset.yaml   # dataset description (3 classes)
├─ dataset\accident feature\    # train/valid/test splits
├─ yolo11n.pt                     # pretrained checkpoint
├─ scripts\train_cpu.py          # training script (this run will not start automatically)
└─ results\quick_test\          # where training outputs will be stored
```

The script trains for **2 epochs** – just enough to verify that the training
pipeline works without consuming a lot of time or memory.

## Prerequisites
1. **Python 3.11** and the virtual environment `venv` that ships with the
   project.  The environment already contains:
   * `ultralytics==8.4.215`
   * `torch==2.15` (CPU‑only)
2. **Windows** (the commands below use PowerShell).

## Step‑by‑step instructions
1. **Open PowerShell** and navigate to the project root:
   ```powershell
   cd D:\TechGlobal_Major\AI-Traffic-Flow-Optimization
   ```
2. **Activate the virtual environment**:
   ```powershell
   .\venv\Scripts\Activate.ps1
   ```
   You should see the prompt change to indicate the environment is active, e.g.
   `(venv) PS D:\TechGlobal_Major\AI‑Traffic‑Flow‑Optimization>`.
3. **Run the training script**:
   ```powershell
   python scripts\train_cpu.py
   ```
   The script will:
   * Load `yolo11n.pt`.
   * Train for **2 epochs** on the dataset defined in
     `config/vehicle_dataset.yaml`.
   * Store all outputs (weights, logs, plots) under a new folder inside
     `results\quick_test\`. The folder name will be `run1` unless a folder with
     that name already exists – in that case the script automatically appends a
     numeric suffix (`run1_2`, `run1_3`, …) so **no previous runs are overwritten**.
4. **When training finishes** you will see a summary similar to:
   ```
   Results saved to: results/quick_test/run1/
   - best.pt (best model checkpoint)
   - last.pt (final checkpoint after epoch 2)
   - metrics.csv, results.png, etc.
   ```
5. **Inspect the results** – open the generated `results.png` plot or the
   `metrics.csv` file to confirm that loss decreased and that the model learned
   something.

## What to do next?
* If the quick test succeeds, you can increase `epochs` in
  `scripts/train_cpu.py` (e.g., `epochs=20` or more) for a full training run.
* You may also adjust `batch` or `imgsz` if you later add a GPU.
* The script already respects the class names defined in the YAML (`class_0`,
  `class_1`, `class_2`). No changes to the dataset or annotations are made.

---
**Important:** This guide only creates the script and README; it does **not**
start any training automatically. Run the script only when you are ready.
