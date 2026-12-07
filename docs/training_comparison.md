# Training Experiments Comparison

This markdown file is a simple template where you can paste the validation metrics for each staged experiment. After you run a stage with `scripts/train_staged.py`, open the generated `validation_summary.json` inside the stage folder and copy the values into the table below.

| Stage | Epochs | Training time (min) | Precision | Recall | mAP@0.5 | mAP@0.5‑0.95 | Box loss | Classification loss | DFL loss |
|-------|--------|---------------------|-----------|--------|----------|--------------|----------|----------------------|----------|
| Stage 1 | 2 | – | – | – | – | – | – | – | – |
| Stage 2 | 5 | – | – | – | – | – | – | – | – |
| Stage 3 | 10 | – | – | – | – | – | – | – | – |
| Stage 4 | 20 | – | – | – | – | – | – | – | – |
| Stage 5 (optional) | 30 | – | – | – | – | – | – | – | – |

**How to fill the table**
1. After a stage finishes, open the file:
   ```
   results/yolo_training/<stage_folder>/validation_summary.json
   ```
2. Copy the values for `training_time_min` and each metric (`precision`, `recall`, `map50`, `map`, `box_loss`, `cls_loss`, `dfl_loss`).
3. Paste them into the corresponding row in the table above.

When all rows are filled you can easily compare which stage performed best (usually the highest `mAP@0.5‑0.95`). The best stage’s `best.pt` checkpoint can then be used for a final evaluation on the **test** split.
