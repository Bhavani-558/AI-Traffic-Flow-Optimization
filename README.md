# AI-Powered Traffic Flow Optimization System

An end-to-end web platform for urban traffic analysis combining **YOLO11s** computer vision and live geospatial road telemetry. The system detects, tracks, and uniquely counts **13 vehicle classes** in traffic videos, generates browser-ready annotated outputs, and evaluates live road congestion using **TomTom Traffic Flow** and **OpenStreetMap** data inside an interactive web dashboard.

---

## Problem Statement

Urban intersections experience mixed traffic—ranging from two-wheelers and three-wheelers to cars, buses, and heavy trucks—that fixed monitoring workflows fail to capture accurately. Manual traffic surveys are time-consuming, error-prone, and cannot scale across multiple road corridors. Planners also need both visual vehicle-composition counts from video feeds and grounded road speed data to assess congestion reliably without guesswork.

## Project Solution

This project pairs a **YOLO11s** deep learning detection and tracking pipeline with live **TomTom** and **OpenStreetMap** road telemetry behind a **FastAPI** backend and **React** web dashboard. Users can analyze uploaded or bundled traffic videos to obtain unique per-class vehicle counts and annotated H.264 videos, while also inspecting real-time speed-based congestion scores for any selected road location on an interactive map.

## Key Features

- **13-Class YOLO11s Vehicle Detection:** Detects `Hatchback`, `Sedan`, `SUV`, `MUV`, `Bus`, `Truck`, `Three-wheeler`, `Two-wheeler`, `LCV`, `Mini-bus`, `Tempo-traveller`, `Bicycle`, and `Van` using custom-trained YOLO11s weights (`models/best.pt`).
- **Vehicle Tracking & Unique Counting:** Tracks vehicles across frames using IoU and centroid matching to compute unique vehicle totals and per-class breakdowns without double-counting stationary or slow-moving vehicles.
- **Annotated Video Generation:** Produces browser-playable H.264 annotated MP4 videos with bounding boxes, track IDs, class labels, and live count overlays, alongside downloadable CSV and JSON summaries.
- **Live Location-Based Congestion Assessment:** Queries the TomTom Flow Segment Data API and OpenStreetMap Overpass road context to classify congestion levels (`LOW`, `MODERATE`, `HIGH`, `SEVERE`) with a 0–100 speed-reduction score.
- **Interactive Map Dashboard:** Allows users to search locations or click directly on a Leaflet map to inspect road classifications, lane metadata, and live congestion status.
- **Traffic Analytics & Charts:** Visualizes completed detection jobs with interactive Recharts vehicle-class distributions, frame-level timelines, and location congestion summaries.
- **Video Upload & Sample Processing:** Supports custom video uploads (`.mp4`, `.avi`, `.mov`, `.mkv`) as well as three bundled test clips (`day.mp4`, `night.mp4`, `rain.mp4`).

## System Architecture

```mermaid
flowchart LR
    User["User"] --> FE["React Frontend"]
    FE --> API["FastAPI Backend"]

    API --> YOLO["YOLO11s Detection and Tracker"]
    API --> TomTom["TomTom Traffic Flow API"]
    API --> OSM["OpenStreetMap (Overpass API)"]

    YOLO --> Output["Results and Dashboard"]
    TomTom --> Output
    OSM --> Output
```

## Technologies Used

- **Frontend:** React, Vite, Material UI, React Router, Leaflet, Recharts, Axios
- **Backend:** Python, FastAPI, Uvicorn, Pydantic, FFmpeg
- **AI / Computer Vision:** Ultralytics YOLO11s (`models/best.pt`), PyTorch (CPU), OpenCV, NumPy-based IoU + Centroid Tracker
- **APIs and Mapping:** TomTom Flow Segment Data API, OpenStreetMap Overpass API, OpenStreetMap Nominatim
- **Deployment:** Docker, Render Web Service (Docker) & Render Static Site

## How It Works

1. **Select Video or Map Location:** On the dashboard or detection page, the user picks a road coordinate on the interactive map or selects a bundled/uploaded traffic video.
2. **Submit Detection Job:** The React frontend sends the video configuration (`confidence` and `frame_stride`) to the FastAPI backend, which queues background inference.
3. **Detect & Track Vehicles:** YOLO11s detects vehicles across sampled frames while the tracker assigns persistent track IDs and computes unique counts across all 13 vehicle classes.
4. **Generate Outputs:** The backend exports structured CSV/JSON count summaries and transcodes the annotated video to browser-compatible H.264 MP4 using FFmpeg.
5. **Assess Live Road Congestion:** When coordinates are evaluated, the backend fetches live road speeds from TomTom and roadway topology from OpenStreetMap to compute verifiable congestion grades.
6. **Review Results on Dashboard:** The frontend polls job completion and displays the annotated video, interactive analytics charts, downloadable reports, and live congestion insights.

## Application Screenshots

> Screenshots of the live web interface are not yet stored in this repository and will be added once captured.

## Live Demo

- **Frontend Application:** https://ai-traffic-frontend-b0dy.onrender.com
- **Backend API:** https://ai-traffic-backend-rpyf.onrender.com
- **API Documentation (Swagger UI):** https://ai-traffic-backend-rpyf.onrender.com/docs

> *Note: Hosted on Render Free; initial requests after inactivity may take 30–60 seconds while the backend wakes from cold start.*

## Project Repository

- **GitHub:** https://github.com/Bhavani-558/AI-Traffic-Flow-Optimization

## Current Status and Future Scope

### Current Scope & Limitations
- **Prototype Views:** The **Signal Control** (`/signal-control`) and **Simulation** (`/simulation`) pages are early UI prototypes that display raw backend JSON rather than interactive intersection controls.
- **No Physical Signal Control:** The system is a monitoring and analytics platform and does not connect to or control physical traffic signal hardware.
- **No Video-Based Speed Estimation:** Vehicle speeds and congestion grades come exclusively from live TomTom telemetry when road coordinates are provided; uncalibrated video feeds produce vehicle counts and frame activity only.

### Future Work
- Build interactive adaptive signal timing visualizations and multi-approach intersection simulations in the web UI.
- Improve short-term traffic forecasting using historical job records combined with corridor speed patterns.
- Add persistent database and cloud object storage for long-term retention of detection jobs, videos, and analytics history on cloud deployments.
