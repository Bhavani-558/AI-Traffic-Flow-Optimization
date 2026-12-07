import cv2, pathlib, os

video_dir = pathlib.Path(r'D:/TechGlobal_Major/AI-Traffic-Flow-Optimization/results/final_demo')
files = ['fixed_time_simulation.mp4', 'adaptive_simulation.mp4', 'traffic_optimization_comparison.mp4']

for name in files:
    src = video_dir / name
    dst = src.with_name(src.stem + '_h264.mp4')
    if not src.is_file():
        print(f'Source missing: {src}')
        continue
    cap = cv2.VideoCapture(str(src))
    if not cap.isOpened():
        print(f'Cannot open {src}')
        continue
    fps = cap.get(cv2.CAP_PROP_FPS)
    width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    fourcc = cv2.VideoWriter_fourcc(*'avc1')  # H.264
    out = cv2.VideoWriter(str(dst), fourcc, fps, (width, height))
    while True:
        ret, frame = cap.read()
        if not ret:
            break
        out.write(frame)
    cap.release()
    out.release()
    print(f'Converted {src.name} -> {dst.name}')
