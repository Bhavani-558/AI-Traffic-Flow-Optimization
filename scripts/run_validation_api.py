import os, sys, json, datetime

# Project root (absolute path)
project_root = r"D:\TechGlobal_Major\AI-Traffic-Flow-Optimization"
os.chdir(project_root)

# Set custom Ultralytics config directory
ultra_cfg = os.path.join(project_root, "results", "ultralytics_config")
os.makedirs(ultra_cfg, exist_ok=True)
os.environ["YOLO_CONFIG_DIR"] = ultra_cfg

# Paths
config_yaml = os.path.join(project_root, "config", "vehicle_dataset.yaml")
model_path = os.path.join(project_root, "results", "yolo_training", "stage_1", "weights", "best.pt")
output_dir = os.path.join(project_root, "results", "model_evaluation", "validation")
os.makedirs(output_dir, exist_ok=True)

# Prepare log file
log_path = os.path.join(project_root, "results", "model_evaluation", f"validation_log_{datetime.datetime.now().strftime('%Y%m%d_%H%M%S')}.txt")

exit_code = 0
try:
    from ultralytics import YOLO
    model = YOLO(model_path)
    metrics = model.val(data=config_yaml, imgsz=416, batch=1, workers=0, project=output_dir, name="validation", save_json=True)
    # Save metrics to json inside output_dir
    metrics_path = os.path.join(output_dir, "metrics.json")
    with open(metrics_path, "w", encoding="utf-8") as mf:
        json.dump(metrics, mf, indent=2)
except Exception as e:
    exit_code = 1
    metrics = {"error": str(e)}
    # write error to log
    with open(log_path, "w", encoding="utf-8") as lf:
        lf.write(f"Exception during validation: {e}\n")
    sys.exit(exit_code)

# Write log with exit code and metrics
with open(log_path, "w", encoding="utf-8") as lf:
    lf.write("Validation completed successfully.\n")
    lf.write(f"EXIT_CODE={exit_code}\n")
    lf.write(json.dumps(metrics, indent=2))

sys.exit(exit_code)
