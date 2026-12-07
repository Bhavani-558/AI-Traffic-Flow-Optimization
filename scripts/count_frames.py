import pathlib, sys
vis = pathlib.Path(r'D:\TechGlobal_Major\AI-Traffic-Flow-Optimization\results\visualization')
fixed = sorted([p for p in vis.glob('fixed_*.png') if p.is_file()])
adaptive = sorted([p for p in vis.glob('adaptive_*.png') if p.is_file()])
print('fixed', len(fixed))
print('adaptive', len(adaptive))
