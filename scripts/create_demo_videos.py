import os
from moviepy.editor import ImageSequenceClip, clips_array, concatenate_videoclips

project_root = r'D:\TechGlobal_Major\AI-Traffic-Flow-Optimization'
vis_dir = os.path.join(project_root, 'results', 'visualization')
output_dir = os.path.join(project_root, 'results', 'final_demo')
os.makedirs(output_dir, exist_ok=True)

# Gather fixed and adaptive frames (sorted)
fixed_frames = sorted([os.path.join(vis_dir, f) for f in os.listdir(vis_dir) if f.startswith('fixed_') and f.lower().endswith('.png')])
adaptive_frames = sorted([os.path.join(vis_dir, f) for f in os.listdir(vis_dir) if f.startswith('adaptive_') and f.lower().endswith('.png')])

if not fixed_frames:
    raise FileNotFoundError('No fixed simulation frames found')
if not adaptive_frames:
    raise FileNotFoundError('No adaptive simulation frames found')

# Create clips (5 fps)
fixed_clip = ImageSequenceClip(fixed_frames, fps=5)
adaptive_clip = ImageSequenceClip(adaptive_frames, fps=5)

# Ensure same size
if fixed_clip.size != adaptive_clip.size:
    # resize both to the smaller dimensions
    w = min(fixed_clip.w, adaptive_clip.w)
    h = min(fixed_clip.h, adaptive_clip.h)
    fixed_clip = fixed_clip.resize(newsize=(w, h))
    adaptive_clip = adaptive_clip.resize(newsize=(w, h))

# Save individual videos
fixed_path = os.path.join(output_dir, 'fixed_time_simulation.mp4')
adaptive_path = os.path.join(output_dir, 'adaptive_simulation.mp4')
fixed_clip.write_videofile(fixed_path, codec='libx264', audio=False, fps=5, verbose=False, logger=None)
adaptive_clip.write_videofile(adaptive_path, codec='libx264', audio=False, fps=5, verbose=False, logger=None)

# Create side‑by‑side comparison
side_by_side = clips_array([[fixed_clip, adaptive_clip]])
combined_path = os.path.join(output_dir, 'traffic_optimization_comparison.mp4')
side_by_side.write_videofile(combined_path, codec='libx264', audio=False, fps=5, verbose=False, logger=None)

print('Videos created:')
print(fixed_path)
print(adaptive_path)
print(combined_path)
