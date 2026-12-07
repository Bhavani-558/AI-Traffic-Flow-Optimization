import pathlib, subprocess, json, sys

# Absolute paths to ffmpeg & ffprobe as provided
ffmpeg_path = pathlib.Path(r"C:\Users\Dell_PC\AppData\Local\Microsoft\WinGet\Packages\Gyan.FFmpeg.Shared_Microsoft.Winget.Source_8wekyb3d8bbwe\ffmpeg-9.1-full_build-shared\bin\ffmpeg.exe")
ffprobe_path = pathlib.Path(r"C:\Users\Dell_PC\AppData\Local\Microsoft\WinGet\Packages\Gyan.FFmpeg.Shared_Microsoft.Winget.Source_8wekyb3d8bbwe\ffmpeg-9.1-full_build-shared\bin\ffprobe.exe")

# Helper to run a command and capture stdout+stderr
def run(cmd):
    result = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    return result.returncode, result.stdout.strip()

# 1. Check existence
print("--- Existence check ---")
print(f"ffmpeg exists: {ffmpeg_path.is_file()}")
print(f"ffprobe exists: {ffprobe_path.is_file()}")
if not ffmpeg_path.is_file() or not ffprobe_path.is_file():
    sys.exit(1)

# 2. Print version information
print("--- Version info ---")
rc, out = run([str(ffmpeg_path), "-version"])
print("ffmpeg version output:\n", out)
rc, out = run([str(ffprobe_path), "-version"])
print("ffprobe version output:\n", out)

# Directories and files
video_dir = pathlib.Path(r"D:/TechGlobal_Major/AI-Traffic-Flow-Optimization/results/final_demo")
original_files = ["fixed_time_simulation.mp4", "adaptive_simulation.mp4", "traffic_optimization_comparison.mp4"]

# Function to probe a file and return dict
def probe(file_path):
    rc, out = run([str(ffprobe_path), "-v", "error", "-print_format", "json", "-show_streams", "-show_format", str(file_path)])
    if rc != 0:
        return {"error": out}
    return json.loads(out)

# 3. Inspect original videos
print("--- Original video inspection ---")
orig_info = {}
for name in original_files:
    p = video_dir / name
    info = probe(p)
    orig_info[name] = info
    print(f"{name}:", json.dumps(info, indent=2))

# 4. Convert each video to H.264
print("--- Conversion to H.264 ---")
converted_files = []
for name in original_files:
    src = video_dir / name
    dst = video_dir / (pathlib.Path(name).stem + "_h264.mp4")
    cmd = [
        str(ffmpeg_path), "-y", "-i", str(src),
        "-c:v", "libx264", "-preset", "medium", "-crf", "22", "-pix_fmt", "yuv420p",
        "-movflags", "+faststart",
        str(dst)
    ]
    rc, out = run(cmd)
    if rc != 0:
        print(f"Conversion failed for {name}: {out}")
    else:
        print(f"Converted {name} -> {dst.name}")
        converted_files.append(dst)

# 5. Verify converted files
print("--- Verification of converted videos ---")
converted_info = {}
for dst in converted_files:
    info = probe(dst)
    converted_info[dst.name] = info
    print(f"{dst.name}:", json.dumps(info, indent=2))

# 6. Decode each converted video to check for errors
print("--- Decoding check (ffmpeg -v error) ---")
decode_errors = {}
for dst in converted_files:
    rc, out = run([str(ffmpeg_path), "-v", "error", "-i", str(dst), "-f", "null", "-"])
    decode_errors[dst.name] = out if out else "No errors"
    print(f"{dst.name} decode: {decode_errors[dst.name]}")

# 7. Summarize results in a table-friendly structure
summary = {
    "original": orig_info,
    "converted": converted_info,
    "decode_errors": decode_errors
}
print("--- Summary JSON ---")
print(json.dumps(summary, indent=2))
