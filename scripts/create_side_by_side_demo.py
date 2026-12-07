import os
import cv2
import numpy as np

project_root = r'D:\TechGlobal_Major\AI-Traffic-Flow-Optimization'
vis_dir = os.path.join(project_root, 'results', 'visualization')
output_dir = os.path.join(project_root, 'results', 'final_demo')
os.makedirs(output_dir, exist_ok=True)

# Collect fixed and adaptive frames
fixed_frames = sorted([f for f in os.listdir(vis_dir) if f.startswith('fixed_') and f.lower().endswith('.png')])
adaptive_frames = sorted([f for f in os.listdir(vis_dir) if f.startswith('adaptive_') and f.lower().endswith('.png')])

if len(fixed_frames) != len(adaptive_frames):
    raise ValueError('Fixed and adaptive frame counts differ')

# Determine size from first frame
sample_path = os.path.join(vis_dir, fixed_frames[0])
img_sample = cv2.imread(sample_path)
height, width, _ = img_sample.shape

# Define video writer (5 fps)
fourcc = cv2.VideoWriter_fourcc(*'mp4v')
out_path = os.path.join(output_dir, 'traffic_optimization_comparison.mp4')
writer = cv2.VideoWriter(out_path, fourcc, 5, (width*2, height))

for f_fixed, f_adapt in zip(fixed_frames, adaptive_frames):
    img_fixed = cv2.imread(os.path.join(vis_dir, f_fixed))
    img_adapt = cv2.imread(os.path.join(vis_dir, f_adapt))
    # Resize if needed
    if img_fixed.shape != img_adapt.shape:
        img_adapt = cv2.resize(img_adapt, (width, height))
    # Concatenate side by side
    combined = np.concatenate((img_fixed, img_adapt), axis=1)
    writer.write(combined)

writer.release()
print('Created side-by-side video:', out_path)
