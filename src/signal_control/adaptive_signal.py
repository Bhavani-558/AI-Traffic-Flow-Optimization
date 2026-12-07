import os
import csv
import json
import random
from pathlib import Path

# Paths
PROJECT_ROOT = Path(r"D:\TechGlobal_Major\AI-Traffic-Flow-Optimization")
VEHICLE_COUNTS_CSV = PROJECT_ROOT / "results" / "detection" / "vehicle_counts.csv"
OUTPUT_DIR = PROJECT_ROOT / "results" / "signal_simulation"
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

# Configuration
CYCLES = 10  # number of signal cycles to simulate
MIN_GREEN = 10  # seconds
MAX_GREEN = 60  # seconds
YELLOW_TIME = 5  # seconds

# Mapping of conditions to directions (for demo purposes)
CONDITION_TO_DIRECTION = {
    "day": "NORTH",
    "night": "SOUTH",
    "rain": "EAST",
    # WEST will receive any remaining demand (or zero)
}

# Helper to aggregate vehicle counts per direction from CSV
def load_counts() -> dict:
    direction_counts = {"NORTH": 0, "SOUTH": 0, "EAST": 0, "WEST": 0}
    with VEHICLE_COUNTS_CSV.open(newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            cond = row["condition"].lower()
            count = int(row["vehicle_count"]) if row["vehicle_count"].isdigit() else 0
            direction = CONDITION_TO_DIRECTION.get(cond, "WEST")
            direction_counts[direction] += count
    return direction_counts

# Simple proportional green-time allocation (per cycle)
def allocate_green_times(demand: dict) -> dict:
    # For a four‑way intersection we treat opposite directions as a pair
    pairs = {
        "NS": demand["NORTH"] + demand["SOUTH"],
        "EW": demand["EAST"] + demand["WEST"]
    }
    total = sum(pairs.values()) or 1  # avoid division by zero
    green_times = {}
    for pair, d in pairs.items():
        proportion = d / total
        # Scale proportion to the range between MIN_GREEN and MAX_GREEN
        green = max(MIN_GREEN, min(int(proportion * (MIN_GREEN + MAX_GREEN)), MAX_GREEN))
        green_times[pair] = green
    return green_times

# Simulation
def run_simulation():
    base_demand = load_counts()
    # For each cycle we add a small random fluctuation to mimic varying traffic
    records = []
    for cycle in range(1, CYCLES + 1):
        demand = {
            direction: max(0, int(base_demand[direction] * (0.8 + 0.4 * random.random())))
            for direction in base_demand
        }
        green_times = allocate_green_times(demand)
        pair_to_dirs = {"NS": ["NORTH", "SOUTH"], "EW": ["EAST", "WEST"]}
    for pair, green in green_times.items():
        dirs = pair_to_dirs[pair]
        total_demand = demand[dirs[0]] + demand[dirs[1]]
        records.append({
            "cycle": cycle,
            "direction_pair": pair,
            "green_time_s": green,
            "yellow_time_s": YELLOW_TIME,
            "demand": total_demand
        })
    # Write CSV
    csv_path = OUTPUT_DIR / "signal_timing.csv"
    with csv_path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=["cycle", "direction_pair", "green_time_s", "yellow_time_s", "demand"])
        writer.writeheader()
        writer.writerows(records)
    # Summary JSON
    summary = {
        "total_cycles": CYCLES,
        "min_green_s": MIN_GREEN,
        "max_green_s": MAX_GREEN,
        "average_green_times_s": {
            "NS": sum(r["green_time_s"] for r in records if r["direction_pair"] == "NS") / CYCLES,
            "EW": sum(r["green_time_s"] for r in records if r["direction_pair"] == "EW") / CYCLES
        },
        "yellow_time_s": YELLOW_TIME
    }
    json_path = OUTPUT_DIR / "signal_simulation_summary.json"
    with json_path.open("w", encoding="utf-8") as f:
        json.dump(summary, f, indent=2)
    # Report markdown
    report_path = OUTPUT_DIR / "signal_simulation_report.md"
    with report_path.open("w", encoding="utf-8") as f:
        f.write("# Adaptive Traffic Signal Simulation Report\n\n")
        f.write(f"**Project**: AI‑Powered Traffic Flow Optimization\n\n")
        f.write(f"**Simulation cycles**: {CYCLES}\n\n")
        f.write("## Adaptive vs Fixed‑time Comparison\n\n")
        f.write("- **Fixed‑time**: each direction pair gets a constant 30 s green (plus 5 s yellow).\n")
        f.write("- **Adaptive**: green time varies between 10 s and 60 s according to vehicle demand (see `signal_timing.csv`).\n\n")
        f.write("## Results Summary (average green time per pair)\n\n")
        f.write(f"- NS average green: {summary['average_green_times_s']['NS']:.1f}s\n")
        f.write(f"- EW average green: {summary['average_green_times_s']['EW']:.1f}s\n\n")
        f.write("The adaptive controller allocates longer greens to the pair with higher demand, respecting the min/max limits and ensuring a safe yellow transition. No conflicting directions receive green simultaneously.\n")
    print("Simulation complete. Files written to", OUTPUT_DIR)

if __name__ == "__main__":
    run_simulation()
