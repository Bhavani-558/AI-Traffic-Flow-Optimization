import os, sys, csv, json, datetime
from pathlib import Path

# Set up paths
project_root = Path(r"D:\TechGlobal_Major\AI-Traffic-Flow-Optimization")

# Ensure custom Ultralytics config to avoid AppData permission issues
ultra_cfg = project_root / "results" / "ultralytics_config"
ultra_cfg.mkdir(parents=True, exist_ok=True)
os.environ["YOLO_CONFIG_DIR"] = str(ultra_cfg)

# Load YOLO model via API
model_path = project_root / "results" / "yolo_training" / "stage_1" / "weights" / "best.pt"
try:
    from ultralytics import YOLO
    model = YOLO(str(model_path))
except Exception as e:
    sys.stderr.write(f"Failed to import Ultralytics or load model: {e}\n")
    sys.exit(1)

# Input folders
conditions = ["day", "night", "rain"]
input_base = project_root / "dataset" / "extracted_frames"

# Output directories
output_base = project_root / "results" / "detection"
output_base.mkdir(parents=True, exist_ok=True)

# CSV for per‑image vehicle counts
csv_path = output_base / "vehicle_counts.csv"
csv_file = open(csv_path, "w", newline="", encoding="utf-8")
csv_writer = csv.writer(csv_file)
csv_writer.writerow(["image", "condition", "vehicle_count"])

# Summary accumulation
summary = {cond: {"images": 0, "detections": 0} for cond in conditions}

for cond in conditions:
    input_dir = input_base / cond
    if not input_dir.is_dir():
        sys.stderr.write(f"Warning: input folder {input_dir} does not exist. Skipping.\n")
        continue
    # Gather image files (common extensions)
    img_files = list(input_dir.glob("*.jpg")) + list(input_dir.glob("*.jpeg")) + list(input_dir.glob("*.png"))
    summary[cond]["images"] = len(img_files)
    for img_path in img_files:
        try:
            # Run inference; let Ultralytics handle saving annotated image
            results = model.predict(source=str(img_path), save=True,
                                    project=str(output_base), name=cond,
                                    save_txt=False, save_conf=False, verbose=False)
            # Count detections (vehicles assumed to be class 0, but we count all boxes)
            count = sum(len(r.boxes) for r in results)
            summary[cond]["detections"] += count
            csv_writer.writerow([str(img_path), cond, count])
        except Exception as e:
            # Log error but continue processing
            sys.stderr.write(f"Error processing {img_path}: {e}\n")
            csv_writer.writerow([str(img_path), cond, "error"])

csv_file.close()

# Write detection summary JSON
summary_path = output_base / "detection_summary.json"
with open(summary_path, "w", encoding="utf-8") as sf:
    json.dump(summary, sf, indent=2)

print("Vehicle detection pipeline completed.")
print(f"Processed images: {summary}")

sys.exit(0)
