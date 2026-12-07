import os
import csv
import json
import random
from pathlib import Path
import matplotlib
matplotlib.use('Agg')  # headless backend
import matplotlib.pyplot as plt
import matplotlib.patches as patches

# ------------------------------------------------------------
# Configuration (mirrors adaptive_signal settings)
# ------------------------------------------------------------
PROJECT_ROOT = Path(r"D:\TechGlobal_Major\AI-Traffic-Flow-Optimization")
VEHICLE_COUNTS_CSV = PROJECT_ROOT / "results" / "detection" / "vehicle_counts.csv"
OUTPUT_DIR = PROJECT_ROOT / "results" / "visualization"
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

CYCLES = 5  # number of signal cycles to visualize
MIN_GREEN = 10
MAX_GREEN = 60
YELLOW_TIME = 5
FIXED_GREEN = 30  # seconds for fixed‑time controller

# Mapping of conditions to directions (same as adaptive_signal)
COND_TO_DIR = {"day": "NORTH", "night": "SOUTH", "rain": "EAST"}
ALL_DIRS = ["NORTH", "SOUTH", "EAST", "WEST"]

# ------------------------------------------------------------
# Helper functions (same logic as adaptive_signal for consistency)
# ------------------------------------------------------------
def load_counts() -> dict:
    """Aggregate vehicle counts per direction from the detection CSV.
    The mapping follows day→NORTH, night→SOUTH, rain→EAST, other→WEST.
    """
    direction_counts = {d: 0 for d in ALL_DIRS}
    with VEHICLE_COUNTS_CSV.open(newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            cond = row["condition"].lower()
            count = int(row["vehicle_count"]) if row["vehicle_count"].isdigit() else 0
            direction = COND_TO_DIR.get(cond, "WEST")
            direction_counts[direction] += count
    return direction_counts

def allocate_green_times(demand: dict) -> dict:
    """Proportional allocation respecting min/max limits.
    Returns dict with keys 'NS' and 'EW'.
    """
    pairs = {"NS": demand["NORTH"] + demand["SOUTH"],
             "EW": demand["EAST"] + demand["WEST"]}
    total = sum(pairs.values()) or 1
    green_times = {}
    for pair, d in pairs.items():
        proportion = d / total
        green = max(MIN_GREEN, min(int(proportion * (MIN_GREEN + MAX_GREEN)), MAX_GREEN))
        green_times[pair] = green
    return green_times

# Fixed‑time controller – returns constant green times
def fixed_green_times(_: dict) -> dict:
    return {"NS": FIXED_GREEN, "EW": FIXED_GREEN}

# ------------------------------------------------------------
# Simple visualisation helpers
# ------------------------------------------------------------
def draw_intersection(ax, signal_state: dict, remaining: dict, cycle: int, controller: str):
    """Draw a four‑way intersection with signal lights and vehicle counts.
    signal_state: mapping direction → colour ('red','yellow','green')
    remaining: mapping direction pair → seconds remaining for current green
    """
    ax.clear()
    ax.set_aspect('equal')
    ax.set_xlim(-12, 12)
    ax.set_ylim(-12, 12)
    ax.axis('off')
    # roads (simple grey rectangles)
    road_width = 4
    # vertical road
    ax.add_patch(patches.Rectangle((-road_width/2, -12), road_width, 24,
                                   facecolor='lightgrey'))
    # horizontal road
    ax.add_patch(patches.Rectangle((-12, -road_width/2), 24, road_width,
                                   facecolor='lightgrey'))
    # signal boxes at each approach (small squares)
    sig_size = 1.5
    positions = {
        "NORTH": (0, 6.5),
        "SOUTH": (0, -6.5),
        "EAST": (6.5, 0),
        "WEST": (-6.5, 0)
    }
    for direction, (x, y) in positions.items():
        color = signal_state.get(direction, 'red')
        ax.add_patch(patches.Rectangle((x - sig_size/2, y - sig_size/2), sig_size, sig_size,
                                       facecolor=color, edgecolor='black'))
        # remaining time label
        pair = "NS" if direction in ("NORTH", "SOUTH") else "EW"
        ax.text(x, y - 2, f"{remaining[pair]}s", ha='center', va='top', fontsize=8, color='black')
    # title with cycle info
    ax.set_title(f"Cycle {cycle} – {controller} controller", fontsize=12)

def draw_vehicles(ax, demand: dict, direction: str, progress: float):
    """Draw moving vehicles for a given direction.
    progress is a float 0‑1 indicating how far the vehicle has travelled
    through the intersection during its green phase.
    """
    # simple representation: small circles spaced out on the lane
    num = demand[direction]
    if num == 0:
        return
    # spacing on the approach (max 5 vehicles visible for clarity)
    max_visible = min(num, 5)
    spacing = 2.0
    for i in range(max_visible):
        # offset each vehicle a little so they don't overlap
        offset = (i - (max_visible-1)/2) * spacing
        # position depends on direction and progress (0‑1)
        if direction == "NORTH":
            x = offset
            y = 6 - progress * 12  # moves downwards
        elif direction == "SOUTH":
            x = offset
            y = -6 + progress * 12  # moves upwards
        elif direction == "EAST":
            x = 6 - progress * 12
            y = offset
        else:  # WEST
            x = -6 + progress * 12
            y = offset
        ax.add_patch(patches.Circle((x, y), radius=0.4, color='blue'))

def run_visual_simulation():
    base_demand = load_counts()
    # We'll use the same stochastic fluctuation as adaptive_signal for fairness
    for controller_name, green_func in [("Adaptive", allocate_green_times), ("Fixed", fixed_green_times)]:
        for cycle in range(1, CYCLES + 1):
            # Apply random fluctuation to mimic varying traffic (same as adaptive_signal)
            demand = {d: max(0, int(base_demand[d] * (0.8 + 0.4 * random.random()))) for d in ALL_DIRS}
            green_times = green_func(demand)
            # Simulate each direction pair sequentially (NS then EW)
            for pair in ("NS", "EW"):
                green = green_times[pair]
                # Determine which two directions are active in this pair
                dirs = ("NORTH", "SOUTH") if pair == "NS" else ("EAST", "WEST")
                # Simple time steps: we will generate one frame per second of green
                steps = max(1, green)  # at least one frame
                for step in range(steps):
                    progress = step / steps
                    # Build signal state dictionary
                    signal_state = {d: 'red' for d in ALL_DIRS}
                    for d in dirs:
                        signal_state[d] = 'green'
                    # Yellow phase after green (single frame)
                    if step == steps - 1:
                        for d in dirs:
                            signal_state[d] = 'yellow'
                    remaining = {"NS": green - step, "EW": green - step}  # approximate
                    fig, ax = plt.subplots(figsize=(6,6))
                    draw_intersection(ax, signal_state, remaining, cycle, controller_name)
                    # draw vehicles for the active directions
                    for d in dirs:
                        draw_vehicles(ax, demand, d, progress)
                    # save frame
                    img_path = OUTPUT_DIR / f"{controller_name.lower()}_cycle{cycle}_{pair}_step{step}.png"
                    fig.savefig(img_path, dpi=100)
                    plt.close(fig)
    # Final report markdown
    report_path = OUTPUT_DIR / "visual_simulation_report.md"
    with report_path.open("w", encoding="utf-8") as f:
        f.write("# Visual Traffic‑Signal Simulation Report\n\n")
        f.write("## Overview\n\nThis simulation visualises both a **fixed‑time** and an **adaptive** traffic‑signal controller on a four‑way intersection.\n\n")
        f.write("## Inputs\n\nVehicle demand is taken from `results/detection/vehicle_counts.csv` – the same file used by `adaptive_signal.py`. No new detections are performed.\n\n")
        f.write("## Visualisation Samples\n\n")
        # list a few example images (first cycle of each controller)
        for ctrl in ["adaptive", "fixed"]:
            sample = OUTPUT_DIR / f"{ctrl}_cycle1_NS_step0.png"
            if sample.exists():
                f.write(f"### {ctrl.title()} controller – Cycle 1, NS green start\n\n")
                f.write(f"![{ctrl} cycle1]({sample.as_uri()})\n\n")
        f.write("## Comparison\n\nThe adaptive controller allocates green time proportionally to observed demand (see `signal_timing.csv`). The fixed controller always grants 30 s green to each pair, regardless of traffic volume.\n")
    print("Visualization completed. Files written to", OUTPUT_DIR)

if __name__ == "__main__":
    run_visual_simulation()
