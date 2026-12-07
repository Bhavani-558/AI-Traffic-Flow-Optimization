import cv2, json, pathlib, sys

video_dir = pathlib.Path(r'D:/TechGlobal_Major/AI-Traffic-Flow-Optimization/results/final_demo')
files = ['fixed_time_simulation.mp4', 'adaptive_simulation.mp4', 'traffic_optimization_comparison.mp4']
info = {}
for name in files:
    path = video_dir / name
    if not path.is_file():
        info[name] = {'error': 'file not found'}
        continue
    cap = cv2.VideoCapture(str(path))
    if not cap.isOpened():
        info[name] = {'error': 'cannot open with OpenCV'}
        continue
    fps = cap.get(cv2.CAP_PROP_FPS)
    frame_count = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    fourcc = int(cap.get(cv2.CAP_PROP_FOURCC))
    codec = ''.join([chr((fourcc >> 8 * i) & 0xFF) for i in range(4)])
    duration = frame_count / fps if fps else None
    info[name] = {
        'fps': fps,
        'frame_count': frame_count,
        'resolution': f"{width}x{height}",
        'codec': codec,
        'duration': duration,
    }
    cap.release()
print(json.dumps(info, indent=2))
