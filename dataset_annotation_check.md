# Annotation Check Report

**Project:** AI‑Powered Traffic Flow Optimization System
**Dataset examined:** `dataset\accident feature`
**Inspection date:** 2026‑11‑16

---

## 1. Search for configuration / documentation files
The following file patterns were searched recursively inside the dataset directory:
- `data.yaml`
- `data.yml`
- `classes.txt`
- `obj.names`
- `README*`

**Result:** No files matching any of these patterns were found. Therefore the dataset does **not** contain an explicit class‑name mapping or a data configuration file.

---

## 2. Class‑ID occurrence count
All YOLO annotation (`*.txt`) files were read (including the three empty ones). The first integer on each non‑empty line is the class ID.

| Class ID | Number of annotation lines |
|----------|----------------------------|
| 0 | 155 |
| 1 | 2 095 |
| 2 | 6 553 |
| **Total (non‑empty)** | **8 803** |

There are **8 806** annotation files in total; **3** of them are empty (see section 3). The counts above therefore reflect the 8 803 files that contain at least one line.

---

## 3. Empty annotation files
Three label files contain no lines:
1. `dataset\accident feature\train\labels\severityV4_47_jpg.rf.2a7cbff229200d6a73152475435b2c7c.txt`
2. `dataset\accident feature\train\labels\severityV4_47_jpg.rf.4994715ee4321bd5c80a818cab3b30a7.txt`
3. `dataset\accident feature\train\labels\traffic_img44_jpg.rf.d1b725e48b9188db80894cc7ff6c7408.txt`

All other annotation files contain at least one line.

---

## 4. Bounding‑box validity
Each non‑empty line was parsed as:
```
<class_id> <center_x> <center_y> <width> <height>
```
The script verified that:
- All five values are present.
- `center_x`, `center_y`, `width`, `height` are numeric.
- Every coordinate lies in the range **0 ≤ value ≤ 1**.
- The box stays inside the normalized image frame (i.e., `center_x − width/2 ≥ 0`, `center_x + width/2 ≤ 1`, similarly for `y`).

**Result:** No invalid entries were found. All bounding boxes are properly normalized and within image bounds.

---

## 5. Official class‑name mapping
Because the search in step 1 returned no `classes.txt`, `obj.names`, `data.yaml` or similar files, there is **no official class‑name mapping** supplied with the dataset. The meaning of the class IDs (including ID 2) cannot be confirmed from the available files.

---

## 6. Summary
- The dataset contains 8 806 images and a matching number of annotation files.
- Three annotation files are empty.
- Annotation lines use three class IDs (0, 1, 2) with the distribution shown above; no other IDs appear.
- All bounding‑box coordinates are valid and normalized.
- No documentation or mapping file that links class IDs to human‑readable vehicle categories is present.

---

**Conclusion:** The annotation files are internally consistent, but the lack of a class‑name mapping means you cannot determine which vehicle categories the IDs correspond to without external information.

*Report generated automatically on 2026‑11‑16.*