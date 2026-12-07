import os, sys
# Set custom config dir before importing ultralytics
os.environ["YOLO_CONFIG_DIR"] = r"D:\TechGlobal_Major\AI-Traffic-Flow-Optimization\results\ultralytics_config"
try:
    import ultralytics
    print("ultralytics version", ultralytics.__version__)
except Exception as e:
    sys.stderr.write(f"Import error: {e}\n")
    sys.exit(1)
