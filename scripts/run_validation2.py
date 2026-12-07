import os, subprocess, sys, datetime, pathlib

# Project root (absolute path)
project_root = r"D:\TechGlobal_Major\AI-Traffic-Flow-Optimization"

os.chdir(project_root)

# Set custom Ultralytics config directory via environment variable
ultra_cfg = os.path.join(project_root, "results", "ultralytics_config")
os.makedirs(ultra_cfg, exist_ok=True)
os.environ["YOLO_CONFIG_DIR"] = ultra_cfg

# Paths for arguments (absolute)
python_exe = os.path.join(project_root, "venv", "Scripts", "python.exe")
config_yaml = os.path.join(project_root, "config", "vehicle_dataset.yaml")
model_path = os.path.join(project_root, "results", "yolo_training", "stage_1", "weights", "best.pt")
project_out = os.path.join(project_root, "results", "model_evaluation", "validation")
# Create unique log filename
timestamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
log_path = os.path.join(project_root, "results", "model_evaluation", f"validation_log_{timestamp}.txt")

os.makedirs(project_out, exist_ok=True)
os.makedirs(os.path.dirname(log_path), exist_ok=True)

# Build command
cmd = [
    python_exe,
    "-m",
    "ultralytics",
    "detect",
    "val",
    f"data={config_yaml}",
    f"model={model_path}",
    "imgsz=416",
    "batch=1",
    "workers=0",
    f"project={project_out}",
    "name=validation",
    "--save-json",
]

# Run command, capture output
with open(log_path, "w", encoding="utf-8") as log_file:
    result = subprocess.run(cmd, stdout=log_file, stderr=subprocess.STDOUT, cwd=project_root)
    log_file.write(f"\nEXIT_CODE={result.returncode}\n")

sys.exit(result.returncode)
