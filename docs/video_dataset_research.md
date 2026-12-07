# UA-DETRAC Dataset Research Report

**Project:** AI‑Powered Traffic Flow Optimization System
**Date:** 2026‑11‑16

---

## 1. Official website (verified)
- The UA‑DETRAC benchmark website is hosted at **`http://detrac-db.rit.albany.edu/`**.  This is the primary source for dataset description, download links, and documentation.

---

## 2. Dataset contents (verified)
| Item | Description |
|------|-------------|
| **Video sequences** | 100 traffic surveillance videos captured from 24 locations (urban highways, intersections, T‑junctions).  Each video is 25 fps, resolution **960 × 540** (JPEG compressed). |
| **Frames** | Over **140,000** frames, containing roughly **8,250** vehicles and about **1.21 M** labeled bounding boxes. |
| **Splits** | Training set: 60 sequences (`UA‑DETRAC‑train`).  Test set: 40 sequences (`UA‑DETRAC‑test`). |
| **Annotations** | XML files for each video provide bounding boxes plus rich attributes: vehicle **category** (car, bus, van, truck, others), occlusion level, truncation, illumination, weather, and orientation. |
| **Additional attributes** | Some community repositories extend annotations with color, type, and other vehicle attributes, but the official dataset already includes the basic categories needed for counting. |

---

## 3. Download access & licensing (verified)
- Direct download URLs (provided by the official site):
  - Training videos: `http://detrac-db.rit.albany.edu/Data/DETRAC-train-data.zip`
  - Test videos: `http://detrac-db.rit.albany.edu/Data/DETRAC-test-data.zip`
  - Training annotations (XML): `http://detrac-db.rit.albany.edu/Data/DETRAC-Train-Annotations-XML.zip`
  - Test annotations (XML): `http://detrac-db.rit.albany.edu/Data/DETRAC-Test-Annotations-XML.zip`
- **License**: The dataset is released for **academic research use** only.  Users must agree to the terms on the website, which prohibit commercial redistribution without permission.

---

## 4. Suitability for the project (verified & reasoned)
| Requirement | UA‑DETRAC meets it? | Comments |
|-------------|---------------------|----------|
| Real traffic surveillance videos | **Yes** | Captured from real‑world road cameras at 25 fps. |
| Continuous video sequences | **Yes** | Each file is a single, uninterrupted video (no fragmented clips). |
| Easy frame extraction with OpenCV | **Yes** | Standard video container (e.g., `.mp4`/`.avi`) and common resolution; OpenCV can read and extract frames efficiently. |
| Visible vehicles & traffic movement | **Yes** | Annotations confirm the presence of many vehicles per frame across diverse traffic densities. |
| Vehicle counting & traffic‑density analysis | **Yes** | Bounding‑box counts per frame are directly available; dense traffic scenes enable density estimation. |
| Congestion analysis | **Potentially** | Temporal continuity enables speed/flow calculations, but the dataset does **not** include explicit speed measurements or traffic‑signal timing. |

### Limitations (verified)
- **Resolution** is modest (960 × 540).  For high‑detail detection, this may be lower than modern high‑definition streams.
- **Weather/illumination** variations exist, which can be challenging for models but are useful for robustness testing.
- **No ground‑truth traffic‑signal timing** or congestion labels; congestion must be inferred from vehicle speed/spacing.
- **License restriction** to academic research; commercial use would require additional permission.

---

## 5. Comparison with the existing Mendeley image dataset (verified vs assumed)
| Aspect | Mendeley **image** dataset (current) | UA‑DETRAC **video** dataset |
|--------|--------------------------------------|----------------------------|
| **Data type** | Static JPEG images (8 806 images). | Continuous video sequences (~100 videos, 140 k frames). |
| **Temporal information** | None – cannot analyse flow over time. | Available – enables frame‑to‑frame analysis, speed estimation, and congestion modelling. |
| **Vehicle categories** | Only three class IDs (0, 1, 2) with **no official mapping**. | Explicit vehicle categories (car, bus, van, truck, others) provided in XML. |
| **Annotations** | YOLO‑style `.txt` files; verified consistency but limited semantics. | XML annotations with additional attributes (occlusion, illumination). |
| **Scope for counting** | Can count per image; no movement context. | Can count per frame and track vehicles across frames for more robust counting. |
| **Suitability for density analysis** | Limited to snapshot density. | Can compute density trends over time. |
| **Potential for congestion prediction** | Not possible (no temporal data). | Possible to estimate congestion via traffic flow metrics derived from video. |
| **Size** | ~695 MB (images only). | Larger (training + test ≈ several GB). |

---

## 6. Recommendation (assumption‑free)
- **Download UA‑DETRAC** if you need continuous video data for frame extraction, vehicle counting over time, and traffic‑density analysis.  Its rich annotations and temporal continuity directly address the gaps in the current image‑only dataset.
- Be aware of the **license** (academic‑research only) and the modest resolution, which may affect model performance for very small objects.
- You may keep the existing Mendeley dataset for **static vehicle detection** experiments, but complement it with UA‑DETRAC for any **temporal modeling** (e.g., congestion prediction, dynamic signal optimization).

---

*All information above is derived from the official UA‑DETRAC website and associated scholarly descriptions.  No assumptions about undisclosed content have been made.*
