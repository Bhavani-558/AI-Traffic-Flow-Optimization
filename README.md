# AI-Powered Traffic Flow Optimization System

An end-to-end urban traffic monitoring and analytics platform combining a fine-tuned **YOLO11s** computer vision pipeline with live **TomTom Traffic Flow** and **OpenStreetMap** road telemetry. The system detects, tracks, and uniquely counts **13 vehicle classes** across traffic videos, generates browser-playable H.264 annotated outputs, and evaluates live road congestion through an interactive **React** and **FastAPI** web application.

## Live Demo

- **Frontend Application:** https://ai-traffic-frontend-b0dy.onrender.com
- **Backend API:** https://ai-traffic-backend-rpyf.onrender.com
- **Swagger API Docs:** https://ai-traffic-backend-rpyf.onrender.com/docs

*(Hosted on Render Free via `render.yaml` and `Dockerfile`; initial backend requests after inactivity may take 30–60 seconds during cold start.)*

## Problem Statement & Proposed Solution

Mixed urban traffic—spanning two-wheelers, three-wheelers, cars, buses, and trucks—cannot be monitored reliably through manual surveys or fixed assumptions. Evaluating corridor demand requires both multi-class visual vehicle counts from video feeds and grounded road speed measurements.

This system pairs a fine-tuned **YOLO11s** detection and multi-object tracking pipeline with **TomTom Traffic Flow** and **OpenStreetMap** context behind a **FastAPI** backend and **React** dashboard. Users can analyze uploaded or bundled traffic videos for unique per-class counts and annotated H.264 playback, while inspecting live speed-based congestion scores for any road location on an interactive map.

## Key Features

- **13-Class YOLO11s Vehicle Detection:** Identifies 13 custom traffic categories (`models/best.pt`) across day, night, and rain conditions.
- **Multi-Frame Tracking & Unique Counting:** Uses IoU and centroid association (`IoUCentroidTracker`) with confidence-weighted class voting to count unique vehicles without double-counting frames.
- **Browser-Ready Annotated Video & Exports:** Encodes annotated detections into H.264 MP4 videos via FFmpeg alongside downloadable `counts.csv` and `summary.json` outputs.
- **Live Location-Based Congestion Assessment:** Queries TomTom Flow Segment Data and OpenStreetMap Overpass roadway topology to compute `0–100` congestion scores and grades (`LOW`, `MODERATE`, `HIGH`, `SEVERE`).
- **Interactive Map Dashboard & Analytics:** Combines an interactive Leaflet map (with OpenStreetMap Nominatim search) and Recharts visualizations for vehicle distributions and detection timelines.
- **Upload & Bundled Sample Processing:** Supports custom uploads (`.mp4`, `.avi`, `.mov`, `.mkv`) plus three bundled test clips (`day.mp4`, `night.mp4`, `rain.mp4`).

## System Architecture

```mermaid
flowchart LR
    classDef inputNode fill:#eff6ff,stroke:#2563eb,color:#0f172a,stroke-width:1.5px
    classDef feNode fill:#ecfeff,stroke:#0891b2,color:#0f172a,stroke-width:1.5px
    classDef apiNode fill:#f0fdf4,stroke:#16a34a,color:#0f172a,stroke-width:1.5px
    classDef aiNode fill:#faf5ff,stroke:#7c3aed,color:#0f172a,stroke-width:1.5px
    classDef geoNode fill:#fff7ed,stroke:#ea580c,color:#0f172a,stroke-width:1.5px
    classDef outNode fill:#f8fafc,stroke:#475569,color:#0f172a,stroke-width:1.5px
    classDef protoNode fill:#fefce8,stroke:#ca8a04,color:#0f172a,stroke-width:1.5px,stroke-dasharray:5 3

    subgraph InputLayer["User / Input Layer"]
        direction TB
        UserOp["Traffic Operator / User"]:::inputNode
        LocInput["Interactive Map & Search Input (Nominatim)"]:::inputNode
        UploadInput["Video Upload (.mp4, .avi, .mov, .mkv)"]:::inputNode
        SampleInput["Sample Video Selection (day.mp4, night.mp4, rain.mp4)"]:::inputNode
        UserOp --> LocInput
        UserOp --> UploadInput
        UserOp --> SampleInput
    end

    subgraph FrontendLayer["React + Vite Frontend"]
        direction TB
        DashPage["Dashboard (/) - Leaflet Map & Health Monitor"]:::feNode
        DetectPage["Vehicle Detection (/vehicle-detection - Upload, Config & 2s Poll)"]:::feNode
        AnalyticsPage["Traffic Analytics (/traffic-analytics - Recharts & Job History)"]:::feNode
    end

    subgraph BackendLayer["FastAPI Backend"]
        direction TB
        HealthAPI["GET /api/health"]:::apiNode
        VideoIngestAPI["POST /api/upload-video & GET /api/sample-videos"]:::apiNode
        RunStatusAPI["POST /api/vehicle-detection/run & GET /status/{job_id}"]:::apiNode
        LocationAPI["POST /api/location/congestion & GET .../congestion/{job_id}"]:::apiNode
        AnalyticsAPI["GET /api/traffic-analytics/jobs & /jobs/{job_id}"]:::apiNode
    end

    subgraph CVLayer["YOLO11s Computer Vision Pipeline"]
        direction TB
        YOLOModel["Fine-Tuned YOLO11s Model (models/best.pt - 13 Vehicle Classes)"]:::aiNode
        Tracker["IoUCentroidTracker & Unique Vehicle Counting"]:::aiNode
        FFmpegOut["FFmpeg Annotation & H.264 MP4 Output (+ counts.csv, summary.json)"]:::aiNode
        YOLOModel --> Tracker --> FFmpegOut
    end

    subgraph GeoLayer["TomTom + OpenStreetMap Location Pipeline"]
        direction TB
        TomTomAPI["TomTom Flow Segment Data API (Live Speeds & Road Closures)"]:::geoNode
        OverpassAPI["OpenStreetMap Overpass API (Road Context & TTL Cache)"]:::geoNode
        CongestEngine["Location Congestion Assessment (0-100 Score & Level)"]:::geoNode
        TomTomAPI --> CongestEngine
        OverpassAPI --> CongestEngine
    end

    subgraph ResultsLayer["Results / Dashboard"]
        direction TB
        DetResults["13-Class Vehicle Counts, CSV/JSON & H.264 Video (/detection_output)"]:::outNode
        LocResults["Live Congestion Level, Speed Ratio & OSM Road Context"]:::outNode
        DashboardView["Dashboard UI: H.264 Player, Recharts Charts & Congestion Cards"]:::outNode
        DetResults --> DashboardView
        LocResults --> DashboardView
    end

    subgraph ProtoLayer["Signal Control / Simulation Prototypes"]
        direction TB
        ProtoUI["/signal-control & /simulation UI Pages (Prototype Views)"]:::protoNode
        MetricsEP["GET /api/metrics (Local Stage-1 JSON / 404 on Render)"]:::protoNode
        SimScript["adaptive_signal.py Offline Script (Prototype - No Hardware Control)"]:::protoNode
        ProtoUI -->|"Requests Raw JSON"| MetricsEP
    end

    %% User Inputs to Frontend
    LocInput --> DashPage
    UploadInput --> DetectPage
    SampleInput --> DetectPage

    %% Frontend Requests to FastAPI
    DashPage -->|"Liveness Check"| HealthAPI
    DashPage -->|"Selected Coordinates"| LocationAPI
    DetectPage -->|"Upload / Sample Selection"| VideoIngestAPI
    DetectPage -->|"Start Detection Job"| RunStatusAPI
    DetectPage -->|"Optional Coordinates"| LocationAPI
    AnalyticsPage -->|"Fetch Jobs & Timelines"| AnalyticsAPI

    %% FastAPI to YOLO11s & Geospatial Pipelines
    RunStatusAPI -->|"Background Worker"| YOLOModel
    LocationAPI -->|"Live Flow Query"| TomTomAPI
    LocationAPI -->|"Road Network Query"| OverpassAPI

    %% Pipelines to Results & Returned to Frontend
    FFmpegOut --> DetResults
    CongestEngine --> LocResults
    DetResults -.->|"summary.json"| RunStatusAPI
    DetResults -.->|"Saved Job Data"| AnalyticsAPI
    RunStatusAPI -.->|"2s Polled Status & Media URLs"| DetectPage
    LocationAPI -.->|"Congestion Grade & Score JSON"| DashPage
    AnalyticsAPI -.->|"Class Totals & Timelines"| AnalyticsPage
    DetResults -.->|"/detection_output H.264 Stream"| DetectPage
    DashPage --> DashboardView
    DetectPage --> DashboardView
    AnalyticsPage --> DashboardView
```

## Technologies Used

- **Frontend:** React, Vite, Material UI, React Router, Leaflet, Recharts, Axios
- **Backend:** Python 3.11, FastAPI, Uvicorn, Pydantic, FFmpeg, Docker (Render)
- **AI / ML:** Ultralytics YOLO11s, PyTorch (CPU), OpenCV, NumPy (`IoUCentroidTracker`)
- **APIs / Mapping:** TomTom Flow Segment Data API, OpenStreetMap Overpass API, OpenStreetMap Nominatim

## Project Folder Structure

```text
AI-Traffic-Flow-Optimization/
├── backend/
│   └── app.py                     # FastAPI server, API routes, background job queue, static mounts
├── src/
│   ├── vehicle_detection/         # detector.py (YOLO11s + FFmpeg), tracker.py, congestion.py
│   ├── traffic_analysis/          # location_congestion.py (TomTom/OSM), analytics.py
│   └── signal_control/            # adaptive_signal.py offline signal timing simulation prototype
├── frontend/
│   ├── src/
│   │   ├── pages/                 # Dashboard, VehicleDetection, TrafficAnalytics & prototype views
│   │   ├── components/            # Sidebar and TopBar layout components
│   │   ├── api.js                 # Axios API client (defaults to http://127.0.0.1:8001)
│   │   ├── detectionPolling.js    # Sequential 2s polling with transient retry handling
│   │   └── persistence.js         # localStorage state helpers for jobs and coordinates
│   ├── tests/                     # vehicleDetectionPolling.test.js (node --test)
│   └── package.json
├── models/
│   └── best.pt                    # Production fine-tuned YOLO11s weights (13 vehicle classes)
├── dataset/
│   └── raw_videos/Dataset/        # Bundled HVSD sample videos (day.mp4, night.mp4, rain.mp4)
├── tests/                         # Backend unittest modules (API, tracker, and congestion tests)
├── config/                        # Vehicle dataset YAML configuration for local experiments
├── docs/                          # Dataset inspection, training template, and video dataset notes
├── scripts/                       # Helper validation, training, and demo generation scripts
├── simulation/                    # Standalone visual simulation script
├── Dockerfile                     # Backend CPU Docker image with FFmpeg and model weights
├── render.yaml                    # Render Blueprint (Docker backend + Static Site frontend)
└── requirements.txt               # Pinned Python dependencies
```

## Dataset & Model

- **Production Model (`models/best.pt`):** Fine-tuned **YOLO11s** (`yolo11s.pt` base, `9,432,823` parameters, `18.27 MB`). Production CPU inference defaults to `YOLO_IMGSZ=416`.
- **Training Dataset Provenance:** Checkpoint metadata inside `models/best.pt` (`train_args`) records training on **`BMD45_640`** (`/content/BMD45_640/data.yaml`) for `30` epochs (`imgsz=640`, `batch=16`, `AdamW`, `lr0=0.000588`, CUDA GPU). *(Source URL and license terms for BMD-45 are not recorded in the repository.)*
- **Verified Validation Metrics (`models/best.pt` at Epoch 30):** Precision `0.6526`, Recall `0.6532`, `mAP@50` `0.6736`, `mAP@50-95` `0.5667`.
- **13 Vehicle Classes:** `0: Hatchback`, `1: Sedan`, `2: SUV`, `3: MUV`, `4: Bus`, `5: Truck`, `6: Three-wheeler`, `7: Two-wheeler`, `8: LCV`, `9: Mini-bus`, `10: Tempo-traveller`, `11: Bicycle`, `12: Van`.
- **Bundled Sample Videos:** `day.mp4` (`3840x2160`, `149` frames, `30.17` fps), `night.mp4` (`1280x590`, `351` decodable frames, `25.07` fps), and `rain.mp4` (`704x432`, `194` frames, `30.13` fps) from HVSD (Mendeley Data DOI `10.17632/zdgmdg7p25.1`). *(Local `dataset/accident feature` and `results/yolo_training/stage_1/` belong to an earlier 3-class CPU experiment, not `models/best.pt`.)*

## System Workflow

1. **Select Input:** On the Dashboard or Vehicle Detection page, pick road coordinates on the Leaflet map (or search via Nominatim) or select a sample/uploaded traffic video.
2. **Queue Job:** The frontend submits the detection settings (`confidence` and `frame_stride`) to FastAPI, which enqueues background processing.
3. **Detect & Track:** YOLO11s detects vehicles across sampled frames while `IoUCentroidTracker` links detections across frames to maintain unique per-class counts.
4. **Generate Media & Reports:** Results are written to `counts.csv` and `summary.json`, and FFmpeg encodes a browser-playable H.264 `annotated.mp4`.
5. **Assess Congestion & Display:** For location requests, FastAPI fetches TomTom speeds and OSM road context to compute congestion scores; the UI polls job progress every 2 seconds and renders the video, Recharts charts, and congestion cards.

## Installation & Setup

### Prerequisites
- **Python 3.11**, **Node.js & npm**, and **FFmpeg** on system `PATH`.
- Root `.env` file with `TOMTOM_API_KEY` for live location congestion lookups (no `.env.example` exists in the repository; `frontend/.env.local` is optional because `frontend/src/api.js` defaults to `http://127.0.0.1:8001`).

### Terminal 1 — Backend (Windows PowerShell)

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install --upgrade pip
pip install -r requirements.txt
uvicorn backend.app:app --reload --host 127.0.0.1 --port 8001
```

*(If using the repository's existing `venv` folder instead, activate `.\venv\Scripts\Activate.ps1`.)*

### Terminal 2 — Frontend (Windows PowerShell)

```powershell
cd frontend
npm ci
npm run dev
```

- **Local Frontend:** `http://localhost:5173` *(permitted by default backend CORS alongside `http://localhost:5174` and `http://127.0.0.1:5174`)*
- **Local Backend & Swagger Docs:** `http://127.0.0.1:8001` and `http://127.0.0.1:8001/docs`

## API Overview

### Core Production Endpoints (`backend/app.py`)

| Method | Endpoint | Purpose |
| :---: | :--- | :--- |
| `GET` | `/api/health` | Service liveness check (`{"status": "ok"}`). |
| `GET` | `/api/sample-videos` | Lists bundled sample clips (`day.mp4`, `night.mp4`, `rain.mp4`). |
| `GET` | `/api/sample-video/{filename}` | Serves a bundled sample video (`video/mp4`). |
| `POST` | `/api/upload-video` | Uploads `.mp4`, `.avi`, `.mov`, or `.mkv` video (`MAX_UPLOAD_MB`). |
| `POST` | `/api/vehicle-detection/run` | Queues background YOLO11s detection and unique counting. |
| `GET` | `/api/vehicle-detection/status/{job_id}` | Async status check returning progress, counts, and output URLs. |
| `GET` | `/api/vehicle-detection/congestion/{job_id}` | Combines detection activity with optional TomTom congestion data. |
| `POST` | `/api/location/congestion` | Returns live TomTom Flow Segment Data and OSM road context. |
| `GET` | `/api/traffic-analytics/jobs` | Lists completed detection jobs for analytics visualizations. |
| `GET` | `/api/traffic-analytics/jobs/{job_id}` | Returns job class breakdown, timeline series, and optional TomTom data. |

### Local Artifact & Prototype Endpoints

| Method | Endpoint | Purpose |
| :---: | :--- | :--- |
| `GET` | `/api/detections`, `/api/traffic` | Read local `results/detection/` and `results/traffic_analysis/` files (local only). |
| `GET` | `/api/metrics` | Prototype route used by `/signal-control` and `/simulation`; reads local Stage-1 validation JSON. |
| `GET` | `/api/videos`, `/api/video/{filename}` | List and serve `_h264.mp4` demo videos from local `results/final_demo/`. |

## Testing & Verification

```powershell
# Backend (from project root with venv activated)
python -m unittest discover -s tests -v

# Frontend (inside frontend/)
cd frontend
node --test
npm run lint
npm run build
```

- **Frontend Results (observed on unchanged code):** `node --test` passed (`10/10`), `npm run lint` passed with `0` errors and `1` warning (unused `Grid` import in `frontend/src/App.jsx`), and `npm run build` succeeded (`vite build` to `frontend/dist/`).
- **Backend Results (observed on unchanged code):** `tests.test_tracker` passed (`3/3`), and the remaining 5 suites passed **`43/44`** with **`1` failure** in `test_render_frame_limit_and_sample_videos_end_to_end` (`rain.mp4` job failed at `42.22%` progress with `[Errno 22] Invalid argument`, while `test_run_sample_rain_end_to_end` passed). Prior repository checks before README updates had recorded `47/47` passes. *(Note: `TestClient` suites require normal local execution outside socket-restricted sandboxes because `socket.socketpair()` is used internally.)*

## Implementation Status & Future Scope

**Current Implementation**
- AI-powered multi-class vehicle detection using a fine-tuned YOLO11s model.
- Vehicle tracking and unique vehicle counting.
- Automated traffic video analysis with annotated video generation.
- Location-based traffic monitoring using TomTom Traffic Flow data.
- Interactive map-based interface with traffic analytics and visualizations.
- Initial signal-control and traffic simulation prototypes (`/signal-control`, `/simulation`, and `src/signal_control/adaptive_signal.py`).

**Future Enhancements**
- Advanced adaptive traffic signal optimization.
- Predictive traffic congestion analysis.
- Multi-intersection traffic coordination.
- Integration with physical traffic signal controllers.
- Real-time vehicle speed estimation and advanced traffic analytics.
