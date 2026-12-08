FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    YOLO_CONFIG_DIR=/tmp/ultralytics \
    TORCH_NUM_THREADS=1 \
    OMP_NUM_THREADS=1 \
    MKL_NUM_THREADS=1 \
    OPENBLAS_NUM_THREADS=1 \
    MALLOC_ARENA_MAX=2 \
    YOLO_IMGSZ=416 \
    MAX_OUTPUT_WIDTH=768 \
    FFMPEG_PRESET=ultrafast \
    FFMPEG_THREADS=1

WORKDIR /app

# Install FFmpeg for H.264 video transcoding and required runtime libraries for OpenCV/PyTorch
RUN apt-get update && apt-get install -y --no-install-recommends \
    ffmpeg \
    libgl1 \
    libglib2.0-0 \
    libsm6 \
    libxext6 \
    libgomp1 \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .

# Install CPU-only PyTorch & torchvision and project dependencies, then keep only opencv-python-headless
RUN pip install --upgrade pip \
    && pip install --no-cache-dir torch==2.15.0+cpu torchvision==0.29.2+cpu --index-url https://download.pytorch.org/whl/cpu \
    && pip install --no-cache-dir -r requirements.txt \
    && pip uninstall -y opencv-python \
    && pip install --no-cache-dir --force-reinstall --no-deps opencv-python-headless==5.0.0.93

# Copy backend, source modules, trained YOLO model, and three sample videos
COPY backend ./backend
COPY src ./src
COPY models/best.pt /app/models/best.pt
COPY dataset/raw_videos/Dataset/day.mp4 dataset/raw_videos/Dataset/night.mp4 dataset/raw_videos/Dataset/rain.mp4 /app/dataset/raw_videos/Dataset/

# Ensure runtime directories exist (override via UPLOADS_DIR / DETECTIONS_DIR when mounting a disk)
RUN mkdir -p /app/results/uploads /app/results/detections /app/results/final_demo /tmp/ultralytics

EXPOSE 8000

CMD ["sh", "-c", "uvicorn backend.app:app --host 0.0.0.0 --port ${PORT:-8000} --workers 1"]
