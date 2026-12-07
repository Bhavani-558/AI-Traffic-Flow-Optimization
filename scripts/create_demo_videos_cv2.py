import os
import cv2
from pathlib import Path

project_root = Path(r'D:\TechGlobal_Major\AI-Traffic-Flow-Optimization')
vis_dir = project_root / 'results' / 'visualization'
output_dir = project_root / 'results' / 'final_demo'
output_dir.mkdir(parents=True, exist_ok=True)

# Collect frame file paths
fixed_frames = sorted([p for p in vis_dir.glob('fixed_*.png') if p.is_file()])
adaptive_frames = sorted([p for p in vis_dir.glob('adaptive_*.png') if p.is_file()])

if not fixed_frames:
    raise FileNotFoundError('No fixed simulation PNG frames found')
if not adaptive_frames:
    raise FileNotFoundError('No adaptive simulation PNG frames found')
if len(fixed_frames) != len(adaptive_frames):
    # Truncate to the shorter sequence to ensure equal length
    min_len = min(len(fixed_frames), len(adaptive_frames))
    fixed_frames = fixed_frames[:min_len]
    adaptive_frames = adaptive_frames[:min_len]
    print(f'Truncated to {min_len} frames for each simulation')

fps = 5.0
fourcc = cv2.VideoWriter_fourcc(*'mp4v')

# Helper to write a video from frames
def write_video(frames, out_path):
    # read first frame to get size
    sample = cv2.imread(str(frames[0]))
    height, width = sample.shape[:2]
    writer = cv2.VideoWriter(str(out_path), fourcc, fps, (width, height))
    for f in frames:
        img = cv2.imread(str(f))
        if img.shape[0] != height or img.shape[1] != width:
            img = cv2.resize(img, (width, height))
        writer.write(img)
    writer.release()

fixed_path = output_dir / 'fixed_time_simulation.mp4'
adaptive_path = output_dir / 'adaptive_simulation.mp4'
comparison_path = output_dir / 'traffic_optimization_comparison.mp4'

# Write individual videos
write_video(fixed_frames, fixed_path)
write_video(adaptive_frames, adaptive_path)

# Write side‑by‑side video
sample = cv2.imread(str(fixed_frames[0]))
height, width = sample.shape[:2]
writer = cv2.VideoWriter(str(comparison_path), fourcc, fps, (width * 2, height))
for f_fixed, f_adapt in zip(fixed_frames, adaptive_frames):
    img_fixed = cv2.imread(str(f_fixed))
    img_adapt = cv2.imread(str(f_adapt))
    # ensure same size
    if img_fixed.shape[:2] != (height, width):
        img_fixed = cv2.resize(img_fixed, (width, height))
    if img_adapt.shape[:2] != (height, width):
        img_adapt = cv2.resize(img_adapt, (width, height))
    combined = cv2.hconcat([img_fixed, img_adapt])
    writer.write(combined)
writer.release()

# Verification function
def verify_video(path):
    exists = path.is_file()
    size = path.stat().st_size if exists else 0
    cap = cv2.VideoCapture(str(path))
    opened = cap.isOpened()
    frame_count = int(cap.get(cv2.CAP_PROP_FRAME_COUNT)) if opened else 0
    fps_val = cap.get(cv2.CAP_PROP_FPS) if opened else 0.0
    duration = frame_count / fps_val if fps_val else 0.0
    cap.release()
    return {
        'path': str(path),
        'exists': exists,
        'size': size,
        'opened': opened,
        'frames': frame_count,
        'fps': fps_val,
        'duration': duration,
    }

for p in [fixed_path, adaptive_path, comparison_path]:
    info = verify_video(p)
    print('---')
    print(info['path'])
    print('Exists:', info['exists'])
    print('Size (bytes):', info['size'])
    print('Opened:', info['opened'])
    print('Frames:', info['frames'])
    print('FPS:', f"{info['fps']:.2f}")
    print('Duration (s):', f"{info['duration']:.2f}")
