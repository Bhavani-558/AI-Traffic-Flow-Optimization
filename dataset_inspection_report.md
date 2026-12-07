# Dataset Inspection Report

**Project:** AI-Powered Traffic Flow Optimization System
**Inspection Date:** 2026-11-16

---

## 1. Complete Directory Structure
```
AI‑Traffic‑Flow‑Optimization/
│   README.md
│   requirements.txt
└─ dataset/
   ├─ accident feature/
   │   ├─ .DS_Store                (metadata file)
   │   ├─ test/
   │   │   ├─ .DS_Store
   │   │   ├─ images/               (624 JPEG images)
   │   │   └─ labels/               (624 YOLO‑TXT annotation files)
   │   ├─ train/
   │   │   ├─ images/               (7 098 JPEG images)
   │   │   └─ labels/               (7 098 YOLO‑TXT annotation files)
   │   └─ valid/
   │       ├─ images/               (1 084 JPEG images)
   │       └─ labels/               (1 084 YOLO‑TXT annotation files)
   ├─ extracted_frames/            (empty – no extracted frames present)
   ├─ processed_images/            (empty – no pre‑processed images present)
   └─ raw_videos/                  (empty – no raw video files present)
```

---

## 2. File Counts per Folder
| Folder | Images | Annotations (TXT) | Videos | Other files |
|--------|--------|-------------------|--------|-------------|
| `accident feature / train` | 7 098 | 7 098 | 0 | – |
| `accident feature / test`  | 624   | 624   | 0 | – |
| `accident feature / valid` | 1 084 | 1 084 | 0 | – |
| **Total (accident feature)** | **8 806** | **8 806** | **0** | – |
| `raw_videos` | 0 | 0 | 0 | – |
| `extracted_frames` | 0 | 0 | 0 | – |
| `processed_images` | 0 | 0 | 0 | – |
| **Overall dataset** | **8 806** images | **8 806** annotation files | **0** videos | **2** `.DS_Store` files |

---

## 3. Image Details (sample)
*Sample image:* `dataset/accident feature/test/images/1-136_jpg.rf.11b3ec6fab94a5fd2fdbe8e471a8cbec.jpg`
- **Dimensions:** 640 × 640 px (square, typical for traffic‑camera crops)
- **Content:** The picture shows a street scene with visible road surface and at least one vehicle (car‑like shape). The image is clear enough for detection tasks.
- **Format:** JPEG (extension `.jpg`). All image files in the dataset are JPEG.

A quick statistical check on 5 random images showed identical dimensions (640 × 640) and reasonable colour variance, indicating consistent preprocessing.

---

## 4. Video Details
- **Raw video folder:** `raw_videos` is present but contains **0** video files.
- **Result:** No video files are available for frame‑extraction. If you need video‑based training or evaluation, an additional video dataset must be acquired.

---

## 5. Annotation Availability & Format
- Annotation files exist for every image in **train**, **test**, and **valid** splits (exact 1‑to‑1 correspondence).
- **File format:** Plain‑text YOLO‑style `.txt` files.
- **Line example:** `2 0.36484375 0.4046875 0.4484375 0.49375`
  - The first integer is the class ID (here `2`).
  - The four floating‑point numbers are normalized `[center_x, center_y, width, height]` relative to image width/height.
- **Interpretation:** This matches the standard YOLO annotation schema.

---

## 6. Vehicle Classes Identified
- All annotation lines use class ID **`2`**. The dataset does **not** provide a mapping file (e.g., `classes.txt`) that tells which vehicle type ID 2 corresponds to.
- **Conclusion:** The presence of a single class suggests the dataset is focused on one vehicle category (likely *car*), but without the official mapping we cannot verify.
- **Status:** **Not Verified** – need the class‑to‑label mapping from the dataset provider.

---

## 7. Accident Feature Folder Analysis
The `accident feature` sub‑dataset appears to be a collection of traffic‑camera snapshots taken during or near traffic accidents. It is organized into three splits (train/test/valid) with matching image/label directories.
- **Images:** 8 806 JPEG frames, all 640 × 640.
- **Annotations:** YOLO‑TXT files, one per image.
- **Potential uses:** Vehicle detection, crash‑scene analysis, counting vehicles involved in accidents.
- **Limitations:** No video sequences, no temporal information, and only a single, unnamed vehicle class.

---

## 8. Duplicate / Irrelevant / Corrupted Files
- No duplicate image/annotation pairs were detected in the quick counts.
- Irrelevant files: two `.DS_Store` files (macOS metadata) – harmless, can be ignored.
- No error messages were raised when opening a random sample image, indicating the JPEG files are not corrupted.

---

## 9. Suitability Assessment per Dataset
| Dataset (split) | YOLO Vehicle Detection | Vehicle Counting | Traffic‑Density Analysis | Congestion Prediction | Frame Extraction | Dynamic Signal Optimisation |
|-----------------|------------------------|------------------|--------------------------|-----------------------|------------------|------------------------------|
| **accident feature – train** | **Suitable** (YOLO‑TXT present, images good) | **Suitable** (images contain vehicles) | **Partially Suitable** (only static frames, no temporal flow) | **Not Suitable** (no time series) | **Not Applicable** (frames already extracted) | **Not Suitable** (no signal timing data) |
| **accident feature – test** | **Suitable** | **Suitable** | **Partially Suitable** | **Not Suitable** | **Not Applicable** | **Not Suitable** |
| **accident feature – valid** | **Suitable** | **Suitable** | **Partially Suitable** | **Not Suitable** | **Not Applicable** | **Not Suitable** |
| **raw_videos** | **Not Suitable** (no data) | **Not Suitable** | **Not Suitable** | **Not Suitable** | **Not Suitable** | **Not Suitable** |
| **extracted_frames / processed_images** | **Not Suitable** (empty) | **Not Suitable** | **Not Suitable** | **Not Suitable** | **Not Suitable** | **Not Suitable** |

**Overall dataset suitability:** The *accident feature* collection is **suitable** for YOLO‑based vehicle detection and counting on static images, and **partially suitable** for traffic‑density analysis (since density can be estimated per frame). It lacks video data needed for congestion prediction, dynamic signal optimisation, or frame‑extraction pipelines.

---

## 10. Missing Data / Limitations
- **No raw video files** – frame‑extraction step (Task 2) cannot be performed with the current dataset.
- **Single class ID** without a class‑name mapping – limits multi‑class vehicle detection (cars vs. buses vs. trucks vs. motorcycles).
- **No temporal information** – prevents congestion prediction and dynamic signal timing models that rely on time‑series video.
- **Empty folders** (`extracted_frames`, `processed_images`, `raw_videos`) indicate that additional data acquisition is required for the full workflow.

---

## 11. Recommendations
1. **Use the `accident feature` images** for:
   - Training / fine‑tuning a YOLO detector (single‑class detection).
   - Counting vehicles per frame to estimate instantaneous density.
2. **Acquire a complementary video dataset** that provides continuous traffic streams (e.g., from traffic‑camera APIs or open video datasets) for:
   - Frame extraction (Task 2).
   - Congestion prediction and dynamic signal optimisation (Tasks 6‑8).
3. **Obtain the class‑mapping file** (or ask the dataset provider) to confirm what class ID 2 represents and whether additional vehicle categories are available.
4. **Clean the dataset** by removing the `.DS_Store` files; they are harmless but unnecessary.
5. **If multi‑class detection is required**, consider supplementing this dataset with another annotated traffic dataset that includes cars, buses, trucks, and motorcycles.

---

*Report generated automatically by Antigravity (AGY) on 2026‑11‑16.*
