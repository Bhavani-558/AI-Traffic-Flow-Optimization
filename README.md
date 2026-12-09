# AI-Powered Traffic Flow Optimization System

An end-to-end computer vision and real-time traffic analytics web application built with **FastAPI**, **React (Vite + Material UI)**, **YOLO11s**, **FFmpeg**, and the **TomTom Traffic Flow API**. The system detects, tracks, and counts 13 classes of vehicles across uploaded or bundled traffic videos, transcodes browser-playable annotated H.264 outputs, and assesses roadway congestion for map coordinates using live TomTom and OpenStreetMap context.

![Python](https://img.shields.io/badge/Python-3.11-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-0.165.0-009688?logo=fastapi&logoColor=white)
![React](https://img.shields.io/badge/React-18.3-61DAFB?logo=react&logoColor=black)
![Vite](https://img.shields.io/badge/Vite-8.3-646CFF?logo=vite&logoColor=white)
![YOLO11s](https://img.shields.io/badge/Model-YOLO11s%20(13%20Classes)-111827)
![Deployment](https://img.shields.io/badge/Deploy-Render%20Free-46E3B7?logo=render&logoColor=black)

---

## Live Links

| Resource | URL |
| :--- | :--- |
| **Live Frontend** | https://ai-traffic-frontend-b0dy.onrender.com |
| **Live Backend API** | https://ai-traffic-backend-rpyf.onrender.com |
| **Interactive API Docs (Swagger UI)** | https://ai-traffic-backend-rpyf.onrender.com/docs |
| **GitHub Repository** | https://github.com/Bhavani-558/AI-Traffic-Flow-Optimization |

> [!NOTE]
> The live deployment runs on **Render Free** (`512 MB` RAM, `0.15` vCPU). If the backend has spun down due to inactivity, the first request can take **30–60+ seconds** to wake up.

---

## Table of Contents

1. [Problem Statement & Objectives](#1-problem-statement--objectives)
2. [Implemented Features](#2-implemented-features)
3. [Frontend Pages & Current Functionality](#3-frontend-pages--current-functionality)
4. [YOLO11s Model & 13 Vehicle Classes](#4-yolo11s-model--13-vehicle-classes)
5. [Vehicle Detection, Tracking & Unique Counting](#5-vehicle-detection-tracking--unique-counting)
6. [Traffic Density & TomTom / OSM Congestion Analysis](#6-traffic-density--tomtom--osm-congestion-analysis)
7. [Adaptive Signal Timing & Current Implementation Status](#7-adaptive-signal-timing--current-implementation-status)
8. [System Architecture](#8-system-architecture)
9. [Technology Stack](#9-technology-stack)
10. [API Endpoint Reference](#10-api-endpoint-reference)
11. [Dataset & Model Details](#11-dataset--model-details)
12. [Local Installation & Execution](#12-local-installation--execution)
13. [Testing & Verification Commands](#13-testing--verification-commands)
14. [Render Deployment Architecture & Instructions](#14-render-deployment-architecture--instructions)
15. [Render Free Limitations](#15-render-free-limitations)
16. [Known Limitations & Future Enhancements](#16-known-limitations--future-enhancements)
17. [Screenshots](#17-screenshots)
18. [Author & Attribution](#18-author--attribution)

---

## 1. Problem Statement & Objectives

### Problem Statement
Fixed-time urban traffic signal plans and manual corridor monitoring struggle to adapt to heterogeneous traffic mixes (two-wheelers, three-wheelers, cars, buses, trucks, and non-motorized bicycles) and sudden changes in road demand. Understanding corridor load requires both automated multi-class visual vehicle counting from camera feeds and grounded real-world road speed data.

### Project Objectives
- **Multi-class visual traffic perception:** Detect, track, and uniquely count **13 distinct vehicle categories** from traffic videos using a custom **YOLO11s** model (`models/best.pt`).
- **Browser-ready output generation:** Produce H.264 annotated videos alongside structured per-job CSV counts and JSON summaries.
- **Grounded congestion assessment:** Combine **TomTom Flow Segment Data** (`currentSpeed` vs. `freeFlowSpeed`) and **OpenStreetMap Overpass** roadway context to report verifiable congestion scores and grades without fabricating speed or signal claims from raw video counts.
- **Responsive full-stack web interface:** Provide an interactive dashboard, job polling workflow, and analytics visualizations deployable on constrained cloud infrastructure (Render Free).
- **Signal simulation research module:** Prototype proportional green-time allocation offline (`src/signal_control/adaptive_signal.py`) as a foundation for future intersection signal timing workflows.

---

## 2. Implemented Features

- **YOLO11s 13-Class Inference (`src/vehicle_detection/detector.py`):** Background job execution supporting bundled sample videos (`day.mp4`, `night.mp4`, `rain.mp4`) and user-uploaded videos (`.mp4`, `.avi`, `.mov`, `.mkv`).
- **IoU + Centroid Multi-Object Tracking (`src/vehicle_detection/tracker.py`):** Assigns persistent track IDs, applies confidence-weighted majority class voting, suppresses duplicate overlapping detections, and computes unique total and per-class counts.
- **H.264 Video Transcoding Pipeline:** Pre-scales wide inputs (`MAX_OUTPUT_WIDTH`) and transcodes OpenCV output via FFmpeg (`libx264`, `yuv420p`, `crf=23`, `faststart`, `FFMPEG_PRESET=ultrafast`) for direct playback in modern browsers.
- **Non-Blocking Job Status & Disk Fallback (`backend/app.py`):** Background worker thread protected by an inference lock with `async def` status lookups and `run_in_threadpool` `summary.json` restoration from disk.
- **Sequential Frontend Polling (`frontend/src/detectionPolling.js`):** Polls job status sequentially every `2000 ms` after settlement, persists job state in `localStorage`, tolerates up to `10` transient network/`5xx`/timeout failures, and provides a manual retry control.
- **Interactive Map & Location Congestion Assessment:** Clickable **Leaflet** map on the Dashboard and coordinate overlays in Detection/Analytics powered by TomTom Flow Segment Data and TTL-cached OpenStreetMap Overpass context.
- **Analytics Charts:** Recharts class distribution and per-frame timeline charts for completed detection jobs (`/api/traffic-analytics/jobs`).

---

## 3. Frontend Pages & Current Functionality

The React application (`frontend/src/App.jsx`) defines six routes:

| Route | Component | Implementation Status | Current Functionality |
| :--- | :--- | :--- | :--- |
| `/` | `Dashboard.jsx` | **Active** | Interactive Leaflet map for clicking or submitting coordinates, live TomTom + OSM location congestion assessment, and backend health monitoring (`/api/health`). |
| `/vehicle-detection` | `VehicleDetection.jsx` | **Active** | Select bundled samples or upload videos (`POST /api/upload-video`), configure `confidence` and `frame_stride`, launch YOLO11s jobs, poll progress every 2s, play annotated H.264 video, download CSV/JSON outputs, and inspect optional TomTom location congestion. |
| `/traffic-analytics` | `TrafficAnalytics.jsx` | **Active** | Browse stored detection jobs (`GET /api/traffic-analytics/jobs`), visualize 13-class totals and detection timelines with Recharts, and query TomTom location analytics. |
| `/signal-control` | `SignalControl.jsx` | **Prototype View** | Calls `GET /api/metrics` and pretty-prints the raw JSON payload. Returns `404` on the hosted Render backend because local `results/` artifacts are excluded by `.dockerignore`. |
| `/simulation` | `Simulation.jsx` | **Prototype View** | Calls `GET /api/metrics` and pretty-prints the raw JSON payload. Returns `404` on the hosted Render backend because local `results/` artifacts are excluded by `.dockerignore`. |
| `/video-comparison` | `VideoComparison.jsx` | **Local-Only View** | Lists and streams `_h264.mp4` comparison videos from local `results/final_demo/` via `/api/videos` and `/api/video/{filename}` (unavailable on Render Free Docker deploy). |

---

## 4. YOLO11s Model & 13 Vehicle Classes

### Production Weights vs. Other Repository Checkpoints

| Artifact Path | Role in Repository | Architecture / Classes | File Size |
| :--- | :--- | :--- | :--- |
| **`models/best.pt`** | **Production Deployment Model** (configured via `YOLO_MODEL_PATH`) | **YOLO11s** (`9,432,823` parameters, `nc = 13` custom traffic classes) | `18.27 MB` |
| `yolo11n.pt` | Base Ultralytics pretrained file present in repo root (not used in production) | YOLO11n (`nc = 80` COCO classes) | `5.35 MB` |
| `results/yolo_training/stage_1/weights/last.pt` | Unrelated early 3-class `accident feature` training test checkpoint (`README_training.md`, not used in production) | 3 classes (`class_0`, `class_1`, `class_2`) | `5.22 MB` |

> [!IMPORTANT]
> Only **`models/best.pt`** is baked into the Docker image and used by the production inference service. Metrics in `results/yolo_training/stage_1/validation_summary.json` belong to the separate 3-class `stage_1` experiment and do **not** measure the 13-class `models/best.pt` model.

### All 13 Custom Vehicle Classes

Defined in `src/traffic_analysis/analytics.py` and `src/vehicle_detection/detector.py`:

| Class ID | Class Name | Class ID | Class Name |
| :---: | :--- | :---: | :--- |
| `0` | `Hatchback` | `7` | `Two-wheeler` |
| `1` | `Sedan` | `8` | `LCV` |
| `2` | `SUV` | `9` | `Mini-bus` |
| `3` | `MUV` | `10` | `Tempo-traveller` |
| `4` | `Bus` | `11` | `Bicycle` |
| `5` | `Truck` | `12` | `Van` |
| `6` | `Three-wheeler` | — | — |

---

## 5. Vehicle Detection, Tracking & Unique Counting

The inference pipeline in `src/vehicle_detection/detector.py` and `src/vehicle_detection/tracker.py` processes each video job as follows:

1. **Input Preparation (`_prescale_video_input`):** If a source video exceeds `MAX_OUTPUT_WIDTH` (`768 px` by default both locally and on Render via `DEFAULT_MAX_OUTPUT_WIDTH`; non-positive values like `0` fall back to `768`, so raise `MAX_OUTPUT_WIDTH` above the input width to avoid downscaling), FFmpeg pre-scales it with `libx264` (`FFMPEG_PRESET=ultrafast`, `FFMPEG_THREADS=1`) prior to OpenCV decoding to reduce decode overhead and RAM usage.
2. **Thread & Inference Guardrails:** `_configure_torch_cpu` caps PyTorch/BLAS thread counts (`TORCH_NUM_THREADS` defaults to `2` locally vs. `1` on Render, alongside `OMP_NUM_THREADS`, `MKL_NUM_THREADS`, and `OPENBLAS_NUM_THREADS`). Periodic garbage collection runs every `25` processed frames (`DEFAULT_GC_INTERVAL=25`).
3. **Frame Sampling & Detection Parameters:**
   - `YOLO_IMGSZ`: defaults to `416`
   - `confidence`: validated in `(0.0, 1.0]`, defaults to `0.25`
   - `frame_stride`: validated in `{1, 2, 3}`, defaults to `2` (processes every 2nd frame)
   - `MAX_DETECTION_FRAMES`: defaults to `450` on Render Free (`0` = no limit locally)
4. **Tracking & Unique Counting (`IoUCentroidTracker`):**
   - Associates detections across sampled frames using IoU matching (`iou_threshold=0.20`) with a normalized centroid-distance fallback (`max_centroid_dist_ratio=0.10`).
   - Adapts track lifetime (`max_age = max(6, 12 // frame_stride)`) and confirmation hits (`min_hits = 2 if frame_stride <= 2 else 1` in `VehicleDetector`).
   - Uses confidence-weighted majority voting across track history so fluctuating frame labels converge to a stable class per vehicle.
   - Suppresses overlapping duplicate boxes (`duplicate_iou_threshold=0.90`) and supports an optional `CountingLine`.
5. **Browser-Playable Encoding (`transcode_to_h264`):** Writes raw OpenCV frames and transcodes the final video with FFmpeg (`libx264`, `-preset ultrafast`, `-crf 23`, `-pix_fmt yuv420p`, `-movflags +faststart`, timeout `300s`).
6. **Outputs Written per Job:** `annotated.mp4`, `counts.csv`, and `summary.json` saved under `DETECTIONS_DIR/<job_id>/` and served via `/detection_output/<job_id>/...`.

> [!NOTE]
> The vision pipeline performs **detection, multi-frame tracking, and unique counting only**. It does **not** perform camera calibration or video-based vehicle speed estimation.

---

## 6. Traffic Density & TomTom / OSM Congestion Analysis

Real-world congestion grades are grounded strictly in live external road telemetry rather than inferred solely from uncalibrated video bounding boxes (`src/vehicle_detection/congestion.py`, `src/traffic_analysis/location_congestion.py`):

- **Data Sources:**
  - **TomTom Flow Segment Data API:** Supplies `currentSpeed`, `freeFlowSpeed`, `currentTravelTime`, `freeFlowTravelTime`, `confidence` (filtered against `DEFAULT_MIN_TOMTOM_CONFIDENCE = 0.50`), and `roadClosure`.
  - **OpenStreetMap Overpass API:** Supplies surrounding roadway names, highway classifications, speed limits, and signal/intersection context using an in-memory TTL cache.
- **Congestion Score & Grading Logic:**
  - Speed ratio: $\text{ratio} = \min(\text{currentSpeed} / \text{freeFlowSpeed}, 1.0)$
  - Congestion score ($0\text{–}100$): $\text{round}((1 - \text{ratio}) \times 100)$
  - Classification thresholds:
    - `LOW`: $\text{ratio} \ge 0.80$
    - `MODERATE`: $0.60 \le \text{ratio} < 0.80$
    - `HIGH`: $0.30 \le \text{ratio} < 0.60$
    - `SEVERE`: $\text{ratio} < 0.30$ or `roadClosure == true`
- **No-Fabrication Safeguards:**
  - Video-only detection results do **not** invent vehicle speeds or road congestion grades when coordinates / TomTom telemetry are absent.
  - Single-segment location lookups explicitly return `signal_recommendation.status = "no_recommendation"`.

---

## 7. Adaptive Signal Timing & Current Implementation Status

- **Offline Simulation Module (`src/signal_control/adaptive_signal.py`):** Reads local detection counts (`results/detection/vehicle_counts.csv`) and runs proportional North–South / East–West green allocation over a `CYCLES = 10` loop (`MIN_GREEN = 10s`, `MAX_GREEN = 60s`, `YELLOW_TIME = 5s`), writing results to `results/signal_simulation/`. **Current limitation:** due to an indentation bug in `run_simulation()`, `records.append(...)` runs outside the `for cycle in range(1, CYCLES + 1):` loop, so the script currently writes only the final cycle's NS/EW rows to CSV/JSON rather than 10 per-cycle rows (while `average_green_times_s` still divides by `CYCLES = 10`).
- **Web UI Status (`/signal-control` and `/simulation`):** Both pages are **prototype views** that request `GET /api/metrics` (which reads `results/yolo_training/stage_1/validation_summary.json`, not adaptive signal simulation JSON) and pretty-print the raw JSON (`404` on Render Free because `results/` is excluded from the container).
- **Hardware Scope:** This project does **not** interface with or control physical traffic signal hardware.

---

## 8. System Architecture

```mermaid
flowchart LR
    User["User Browser"] -->|"HTTPS / SPA"| FE["React + Vite Frontend (Static Site)"]

    subgraph Backend["FastAPI Backend (backend/app.py)"]
        API["REST Endpoints & Static Mounts"]
        Lock["Inference Lock & Job Queue (MAX_PENDING_DETECTION_JOBS=1)"]
        Worker["Background Thread Worker"]
        YOLO["VehicleDetector: YOLO11s (models/best.pt, imgsz=416)"]
        Tracker["IoUCentroidTracker (13 Vehicle Classes)"]
        FFmpeg["FFmpeg H.264 Transcoder (preset=ultrafast, crf=23)"]
        Congestion["Location & Job Congestion Service"]
        Storage["Disk Storage (DETECTIONS_DIR / UPLOADS_DIR)"]
    end

    FE -->|"REST JSON & Sequential 2s Poll"| API
    API -->|"Enqueue Job (or 429)"| Lock
    Lock --> Worker
    Worker --> YOLO
    YOLO --> Tracker
    Tracker --> FFmpeg
    FFmpeg --> Storage
    API -->|"async Status Lookup / Threadpool JSON Fallback"| Storage
    API --> Congestion
    Congestion -->|"Live Speeds"| TomTom["TomTom Flow Segment API"]
    Congestion -->|"Roadway Context (TTL Cache)"| OSM["OpenStreetMap Overpass API"]
```

---

## 9. Technology Stack

| Layer | Technologies & Pinned Versions |
| :--- | :--- |
| **Backend Web Framework** | Python `3.11`, `fastapi==0.165.0`, `uvicorn[standard]==0.54.0`, `pydantic==2.14.4`, `python-multipart==0.0.34`, `python-dotenv==1.2.4` |
| **Computer Vision & ML** | `ultralytics==8.4.215` (YOLO11s), `torch==2.15.0+cpu`, `torchvision==0.29.2+cpu`, `opencv-python-headless==5.0.0.93`, `numpy==2.4.6`, `pillow==13.0.0` |
| **Data & Video Tooling** | `FFmpeg` (H.264 transcoding & pre-scaling), `pandas==3.1.1`, `matplotlib==3.11.2`, `PyYAML==6.0.4`, `psutil==7.2.2`, `requests==2.34.2` |
| **Frontend UI** | `react ^18.3.1`, `react-dom ^18.3.1`, `react-router-dom ^7.18.6`, `@mui/material ^9.5.0`, `@mui/icons-material ^9.5.0`, `@emotion/react`, `@emotion/styled` |
| **Frontend Visualization & HTTP** | `leaflet ^1.9.4`, `react-leaflet 4.2.1`, `recharts ^3.11.0`, `axios ^1.21.1`, `@reduxjs/toolkit ^1.9.7` |
| **Frontend Build & Lint** | `vite ^8.3.6`, `@vitejs/plugin-react ^6.1.2`, `oxlint ^1.90.0` |
| **Deployment** | Docker (`python:3.11-slim`), Render Blueprint (`render.yaml` — Docker Web Service + Static Site) |

---

## 10. API Endpoint Reference

### Active Production Endpoints

| Method | Endpoint | Description |
| :---: | :--- | :--- |
| `GET` | `/api/health` | Simple liveness check returning `{"status": "ok"}`. |
| `GET` | `/api/sample-videos` | Lists bundled sample clips (`day.mp4`, `night.mp4`, `rain.mp4`). |
| `GET` | `/api/sample-video/{filename}` | Streams a bundled sample video file. |
| `POST` | `/api/upload-video` | Uploads `.mp4`, `.avi`, `.mov`, or `.mkv` video (enforces `MAX_UPLOAD_MB`; HTTP `413` if exceeded). |
| `POST` | `/api/vehicle-detection/run` | Queues YOLO11s detection (`source_type`: `sample\|upload`, `filename`, `confidence` default `0.25`, `frame_stride` `1\|2\|3` default `2`). Returns HTTP `429` if queue is busy. |
| `GET` | `/api/vehicle-detection/status/{job_id}` | `async def` status check returning progress, counts, and URLs, with non-blocking threadpool `summary.json` disk fallback. |
| `GET` | `/api/vehicle-detection/congestion/{job_id}` | Combines a completed detection job with optional `latitude`, `longitude`, and `address` TomTom congestion telemetry. |
| `POST` | `/api/location/congestion` | Assesses live TomTom Flow Segment Data + OSM context for `latitude`, `longitude`, and optional `address`/`location_name`. |
| `GET` | `/api/traffic-analytics/jobs` | Lists completed/saved detection jobs for `/traffic-analytics`. |
| `GET` | `/api/traffic-analytics/jobs/{job_id}` | Returns full analytics summary and timeline data for a specific job. |

### Static Mounts

| Mount Path | Local / Container Directory | Purpose |
| :--- | :--- | :--- |
| `/detection_output` | `DETECTIONS_DIR` | Serves per-job `annotated.mp4`, `counts.csv`, and `summary.json`. |
| `/sample_videos` | `SAMPLE_VIDEOS_DIR` | Serves static sample videos directly. |

### Local / Legacy / Prototype Endpoints

> [!NOTE]
> The data and video routes below read from local `results/` artifacts that are excluded from the Render container via `.dockerignore`. They work locally when those files exist and return `404` on Render Free (`/debug/video_dir` still returns HTTP `200` with the resolved directory path string).

| Method | Endpoint | Purpose |
| :---: | :--- | :--- |
| `GET` | `/api/detections` | Reads local detection CSV summary artifacts. |
| `GET` | `/api/traffic` | Reads local traffic analysis outputs. |
| `GET` | `/api/metrics` | Reads local Stage-1 YOLO validation JSON (`results/yolo_training/stage_1/validation_summary.json`), currently requested by `/signal-control` and `/simulation` prototype pages (does not return adaptive signal simulation JSON). |
| `GET` | `/api/videos` | Lists `_h264.mp4` comparison clips under local `results/final_demo/`. |
| `GET` | `/api/video/{filename}` | Streams a local comparison video from `results/final_demo/`. |
| `GET` | `/debug/video_dir` | Returns the resolved `video_dir` path string (`{"video_dir": "..."}`, HTTP `200` on Render; does not return a file listing). |

---

## 11. Dataset & Model Details

- **Production Model (`models/best.pt`):** `18.27 MB` **YOLO11s** weights (`9,432,823` parameters) trained for **13 custom vehicle categories** (`Hatchback` through `Van`).
- **Evaluation Metrics Disclaimer:** Verified precision/recall/mAP evaluation metrics for the 13-class `models/best.pt` model are not stored in the repository; therefore, no unverified accuracy figures are claimed here.
- **Bundled Sample Videos (`dataset/raw_videos/Dataset/`):**
  - `day.mp4` — `3840x2160`, `149` frames, `30.17` fps
  - `night.mp4` — `1280x590`, `351` decodable frames (`352` container header count), `25.07` fps
  - `rain.mp4` — `704x432`, `194` frames, `30.13` fps
- **Excluded / Non-Production Artifacts:** `results/yolo_training/stage_1/weights/last.pt` (`5.22 MB`, 3 classes `class_0..class_2` from an `8,806`-image `accident feature` training smoke test) and repo-root `yolo11n.pt` (`5.35 MB`, 80 COCO classes) are excluded from the Docker deployment and are **not** used by the production inference pipeline.

---

## 12. Local Installation & Execution

### Prerequisites
- **Python 3.11** (matching `requirements.txt` and `Dockerfile`)
- **Node.js & npm** (for the React + Vite frontend)
- **FFmpeg** available on system `PATH` (required for H.264 output transcoding and pre-scaling)

### 1. Clone the Repository

```bash
git clone https://github.com/Bhavani-558/AI-Traffic-Flow-Optimization.git
cd AI-Traffic-Flow-Optimization
```

### 2. Configure & Run the Backend (Port `8001`)

The frontend client (`frontend/src/api.js`) defaults to `http://127.0.0.1:8001` when `VITE_API_BASE_URL` is unset.

```bash
python -m venv .venv
# Windows PowerShell:
.\.venv\Scripts\Activate.ps1
# macOS / Linux:
# source .venv/bin/activate

pip install --upgrade pip
pip install -r requirements.txt
```

Create a root `.env` file with your TomTom API key if you want live location congestion lookups:

```env
TOMTOM_API_KEY=your_tomtom_api_key_here
```

Start the FastAPI backend on port **`8001`**:

```bash
uvicorn backend.app:app --reload --host 127.0.0.1 --port 8001
```

Local interactive API docs will be available at `http://127.0.0.1:8001/docs`.

### 3. Configure & Run the Frontend

Open a second terminal inside `frontend/`:

```bash
cd frontend
npm ci
npm run dev
```

Optionally create `frontend/.env.local` if pointing to a custom backend URL:

```env
VITE_API_BASE_URL=http://127.0.0.1:8001
```

> [!NOTE]
> Default backend CORS rules (`backend/app.py`) allow `http://localhost:5173`, `http://localhost:5174`, and `http://127.0.0.1:5174`. Access the Vite dev server at `http://localhost:5173`, or set `CORS_ORIGINS` if using another origin such as `http://127.0.0.1:5173`.

---

## 13. Testing & Verification Commands

### Backend Tests (Standard Library `unittest`)

Activate your Python virtual environment first (e.g., `.\.venv\Scripts\Activate.ps1` / `source .venv/bin/activate`, or `.\venv\Scripts\Activate.ps1` if using an existing `venv/`), then run from the repository root:

```bash
python -m unittest discover -s tests -v
```

### Frontend Unit Tests, Linter & Production Build

Run from `frontend/`:

```bash
cd frontend
node --test
npm run lint
npm run build
```

---

## 14. Render Deployment Architecture & Instructions

Deployment is defined declaratively in [`render.yaml`](render.yaml) and [`Dockerfile`](Dockerfile):

1. **Backend Service (`ai-traffic-backend` — Render Docker Web Service, `plan: free`):**
   - Base image: `python:3.11-slim` with `ffmpeg` and OpenCV system libraries.
   - Copies `backend/`, `src/`, `models/best.pt`, and the three sample videos (`day.mp4`, `night.mp4`, `rain.mp4`); `.dockerignore` excludes local `results/`, `runs/`, `.env`, `frontend/`, and `yolo11n.pt`.
   - Health check path: `/api/health`.
   - Configured environment variables in `render.yaml`:
     - `YOLO_MODEL_PATH=/app/models/best.pt`
     - `YOLO_CONFIG_DIR=/tmp/ultralytics`
     - `YOLO_IMGSZ=416`
     - `MAX_OUTPUT_WIDTH=768`
     - `MAX_DETECTION_FRAMES=450`
     - `MAX_PENDING_DETECTION_JOBS=1`
     - `MAX_UPLOAD_MB=50`
     - `TORCH_NUM_THREADS=1`, `OMP_NUM_THREADS=1`, `MKL_NUM_THREADS=1`, `OPENBLAS_NUM_THREADS=1`
     - `FFMPEG_PRESET=ultrafast`
     - `FFMPEG_THREADS=1`
     - Secret / CORS settings synced via Render dashboard: `TOMTOM_API_KEY`, `CORS_ORIGINS`, `CORS_ORIGIN_REGEX`
2. **Frontend Service (`ai-traffic-frontend` — Render Static Site):**
   - `rootDir: frontend`
   - Build command: `npm ci && npm run build`
   - Publish path: `dist`
   - Rewrite rule: `/* -> /index.html` for React Router SPA navigation
   - `VITE_API_BASE_URL` wired automatically from `ai-traffic-backend` (`fromService`)

---

## 15. Render Free Limitations

| Constraint | Render Free Behavior & Configured Guardrail |
| :--- | :--- |
| **Cold Starts** | Services spin down after inactivity; initial wake-up requests can take **30–60+ seconds** (frontend uses `30–60s` request timeouts and sequential retry logic). |
| **CPU & RAM Limits** | Runs on **`512 MB` RAM** and **`0.15` vCPU**; `TORCH_NUM_THREADS` is overridden to `1` on Render (`2` locally by default, along with `OMP`/`MKL`/`OPENBLAS`), `MALLOC_ARENA_MAX=2` is set in `Dockerfile`, `YOLO_IMGSZ=416`, and `FFMPEG_PRESET=ultrafast` keeps CPU encoding fast. |
| **Job Concurrency** | Single uvicorn worker (`--workers 1`), serialized `_INFERENCE_LOCK`, and `MAX_PENDING_DETECTION_JOBS=1` on Render (`2` locally by default); concurrent submissions beyond the limit receive HTTP `429`. |
| **Frame & Upload Caps** | Long or large videos are capped on Render Free (`MAX_DETECTION_FRAMES=450` vs. `0` locally, `MAX_OUTPUT_WIDTH=768` both locally and on Render, `MAX_UPLOAD_MB=50` on Render vs. `200` locally, `FFMPEG_TIMEOUT_SECONDS=300`). |
| **Ephemeral Storage** | Container disk under `/app/results/uploads` and `/app/results/detections` is ephemeral and resets on restart or redeploy; only up to `MAX_JOB_HISTORY=25` in-memory jobs are retained while warm. |

---

## 16. Known Limitations & Future Enhancements

### Known Limitations
- **Prototype Signal & Simulation UI Views:** `/signal-control` and `/simulation` display raw `/api/metrics` JSON (`results/yolo_training/stage_1/validation_summary.json` locally; `404` on Render) rather than interactive intersection controls, and `src/signal_control/adaptive_signal.py` currently writes only the final loop cycle due to an indentation bug.
- **No Physical Signal Control or Speed Estimation:** Video pipelines output 13-class unique counts only; real-time speed depends strictly on TomTom coordinate lookups.
- **CPU Inference Throughput on Render Free:** Even with `frame_stride=2`, `YOLO_IMGSZ=416`, and `FFMPEG_PRESET=ultrafast`, `0.15` vCPU makes video detection noticeably slower than GPU-accelerated hosting.
- **No Model Evaluation Report for `models/best.pt`:** Precision/recall/mAP tables for the 13-class production checkpoint are not yet committed to the repository.

### Future Enhancements
- Connect interactive visual dashboards and simulated phase charts to `/signal-control` and `/simulation`.
- Add camera homography / perspective calibration to estimate lane-level speeds from video alongside TomTom telemetry.
- Persist job summaries and outputs to external object storage / database instead of ephemeral container storage.
- Publish validated evaluation benchmarks (`mAP@50`, per-class precision/recall) for `models/best.pt`.

---

## 17. Screenshots

> [!NOTE]
> Curated UI screenshots are not yet stored in this repository. Once captured from the live frontend (`https://ai-traffic-frontend-b0dy.onrender.com`), place images under `docs/screenshots/` and link them in the slots below.

| View | Expected Content | Status |
| :--- | :--- | :--- |
| **Dashboard (`/`)** | Leaflet map, location congestion card, TomTom/OSM breakdown | *Placeholder — screenshot pending capture* |
| **Vehicle Detection (`/vehicle-detection`)** | Sample/upload controls, live progress polling, annotated H.264 player | *Placeholder — screenshot pending capture* |
| **Traffic Analytics (`/traffic-analytics`)** | Job selector, 13-class breakdown bar chart, detection timeline | *Placeholder — screenshot pending capture* |

---

## 18. Author & Attribution

- **Developer / Maintainer:** [Bhavani-558](https://github.com/Bhavani-558)
- **Repository:** [Bhavani-558/AI-Traffic-Flow-Optimization](https://github.com/Bhavani-558/AI-Traffic-Flow-Optimization)
- **External APIs & Open-Source Frameworks:** Ultralytics YOLO11, FastAPI, React, Material UI, Leaflet, Recharts, FFmpeg, TomTom Flow Segment Data API, and OpenStreetMap Overpass API.
