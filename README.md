# AI-Powered Traffic Flow Optimization System

An end-to-end urban traffic monitoring and analytics platform combining a fine-tuned **YOLO11s** computer vision pipeline with live **TomTom Traffic Flow** and **OpenStreetMap** geospatial road context. The system detects, tracks, and uniquely counts **13 vehicle classes** in traffic videos, generates browser-playable H.264 annotated outputs, and evaluates live location-based road congestion through an interactive **React** and **FastAPI** web application.

## Live Demo & Deployment

- **Frontend Application:** https://ai-traffic-frontend-b0dy.onrender.com
- **Backend API:** https://ai-traffic-backend-rpyf.onrender.com
- **Interactive Swagger API Documentation:** https://ai-traffic-backend-rpyf.onrender.com/docs

> **Note:** The backend runs on Render Free and may take approximately **30–60 seconds** to wake up after a period of inactivity.

---

## Problem Statement

Urban intersections experience mixed traffic—ranging from two-wheelers and three-wheelers to cars, buses, and heavy trucks—that fixed monitoring workflows fail to capture accurately. Manual traffic surveys are time-consuming, error-prone, and cannot scale across multiple road corridors. Planners also need both visual vehicle-composition counts from video feeds and grounded road speed data to assess congestion reliably without guesswork.

## Project Solution

This project pairs a **YOLO11s** deep learning detection and tracking pipeline with live **TomTom** and **OpenStreetMap** road telemetry behind a **FastAPI** backend and **React** web dashboard. Users can analyze uploaded or bundled traffic videos to obtain unique per-class vehicle counts and annotated H.264 videos, while also inspecting real-time speed-based congestion scores for any selected road location on an interactive map.

## Key Features

- **13-Class YOLO11s Vehicle Detection:** Detects `Hatchback`, `Sedan`, `SUV`, `MUV`, `Bus`, `Truck`, `Three-wheeler`, `Two-wheeler`, `LCV`, `Mini-bus`, `Tempo-traveller`, `Bicycle`, and `Van` using fine-tuned YOLO11s weights (`models/best.pt`).
- **Vehicle Tracking & Unique Counting:** Tracks vehicles across sampled frames using IoU and centroid matching (`IoUCentroidTracker`) with confidence-weighted class voting to compute unique vehicle totals and per-class breakdowns.
- **Annotated Video Generation:** Transcodes OpenCV detections into browser-compatible H.264 MP4 annotated videos via FFmpeg with bounding boxes, track IDs, class labels, and HUD counters, alongside CSV and JSON summaries.
- **Live Location-Based Congestion Assessment:** Queries the TomTom Flow Segment Data API and OpenStreetMap Overpass roadway topology to classify congestion levels (`LOW`, `MODERATE`, `HIGH`, `SEVERE`) with a `0–100` speed-reduction score.
- **Interactive Map Dashboard:** Enables location search (OpenStreetMap Nominatim) and direct coordinate selection on an interactive Leaflet map with live congestion and road classification summaries.
- **Traffic Analytics & Charts:** Visualizes saved detection jobs with interactive Recharts vehicle-class bar charts, per-frame timelines, and TomTom location congestion insights.
- **Video Upload & Sample Processing:** Supports custom uploads (`.mp4`, `.avi`, `.mov`, `.mkv`) as well as bundled sample videos (`day.mp4`, `night.mp4`, `rain.mp4`).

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
- **Backend:** Python, FastAPI, Uvicorn, Pydantic, FFmpeg
- **AI / Computer Vision:** Ultralytics YOLO11s (`models/best.pt`), PyTorch (CPU), OpenCV, NumPy-based IoU + Centroid Tracker
- **APIs and Mapping:** TomTom Flow Segment Data API, OpenStreetMap Overpass API, OpenStreetMap Nominatim
- **Deployment:** Docker, Render Web Service (Docker) & Render Static Site

## How It Works

1. **Select Video or Map Location:** On the Dashboard or Vehicle Detection page, the user selects coordinates on the Leaflet map (or searches an address) or picks a bundled/uploaded traffic video.
2. **Submit Detection Job:** The React frontend submits the video choice (`confidence` and `frame_stride`) to FastAPI, which validates the input and queues inference on a background worker thread.
3. **Detect & Track Vehicles:** The fine-tuned YOLO11s model detects vehicles across sampled frames while `IoUCentroidTracker` links tracks across frames and counts unique vehicles per class.
4. **Generate Outputs:** Frame-level and aggregate counts are exported to `counts.csv` and `summary.json`, and FFmpeg transcodes the annotated frames into a browser-playable H.264 `annotated.mp4`.
5. **Assess Live Road Congestion:** When coordinates are requested, FastAPI queries TomTom Flow Segment Data and OpenStreetMap Overpass road context to calculate speed ratios, congestion grades, and `0–100` scores.
6. **Review Results on Dashboard:** The frontend sequentially polls job status every 2 seconds and presents the H.264 video player, vehicle class charts, downloadable CSV/JSON outputs, and congestion cards.

## Current Status and Future Scope

### Current Scope & Limitations
- **Prototype Views:** The **Signal Control** (`/signal-control`) and **Simulation** (`/simulation`) pages are early UI prototypes that fetch `GET /api/metrics` and pretty-print raw JSON locally (`404` on Render where local `results/` artifacts are excluded), alongside the standalone prototype script `src/signal_control/adaptive_signal.py`.
- **No Physical Signal Hardware Control:** The system does not connect to, actuate, or execute closed-loop adaptive timing on physical traffic signal controllers.
- **No Video-Based Speed Estimation:** Video analysis computes multi-class detections and unique vehicle counts only; real-time road speed and congestion levels come strictly from live TomTom telemetry when road coordinates are provided.
- **No Predictive Traffic Control:** Future demand forecasting and multi-approach intersection control are not implemented in production.

### Future Work
- Build interactive adaptive signal timing visualizations and multi-approach intersection simulation views connected to live analytics data.
- Research short-term traffic congestion prediction using historical detection job records paired with corridor telemetry.
- Add persistent database and cloud object storage so uploaded videos, job artifacts, and analytics history survive Render Free container restarts.
