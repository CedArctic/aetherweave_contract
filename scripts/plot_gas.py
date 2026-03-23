#!/usr/bin/env python3
"""Plot gas per tree depth with linear fit.

Usage:
    python scripts/plot_gas.py gas_results/deposit_gas_depth32_n500.csv
"""

import argparse
import csv
import os

import matplotlib.pyplot as plt
import numpy as np


def load_csv(path: str) -> tuple[np.ndarray, np.ndarray]:
    indices, gas = [], []
    with open(path) as f:
        reader = csv.DictReader(f)
        for row in reader:
            indices.append(int(row["insert_index"]))
            gas.append(int(row["gas_used"]))
    return np.array(indices), np.array(gas)


def main() -> None:
    parser = argparse.ArgumentParser(description="Plot SMT gas per tree depth")
    parser.add_argument("csv_file", help="CSV from test_gas_experiment.py")
    parser.add_argument(
        "--base-gas", type=int, default=None,
        help="Base gas (non-tree overhead). If not set, uses min observed.",
    )
    parser.add_argument(
        "--label", type=str, default=None,
        help="Operation label for the plot title (e.g. deposit, requestWithdrawal).",
    )
    args = parser.parse_args()

    idx, gas = load_csv(args.csv_file)
    label = args.label or os.path.splitext(os.path.basename(args.csv_file))[0]
    base_gas = args.base_gas if args.base_gas is not None else int(np.min(gas))

    # Estimate effective depth: (gas - base) / gas_per_level
    GAS_PER_LEVEL = 46_377
    est_depth = (gas - base_gas) / GAS_PER_LEVEL
    depth_rounded = np.round(est_depth).astype(int)

    # Bin by depth, compute mean gas
    unique_depths = np.unique(depth_rounded)
    mean_gas = np.array([np.mean(gas[depth_rounded == d]) for d in unique_depths])
    counts = np.array([np.sum(depth_rounded == d) for d in unique_depths])

    # Linear fit
    coeffs = np.polyfit(unique_depths, mean_gas, 1)
    poly = np.poly1d(coeffs)
    ss_tot = np.sum((mean_gas - np.mean(mean_gas)) ** 2)
    r2 = 1 - np.sum((mean_gas - poly(unique_depths)) ** 2) / ss_tot

    print(f"[{label}] gas = {coeffs[0]:,.0f} * depth + {coeffs[1]:,.0f}  (R²={r2:.4f})")
    print(f"  Our estimate:          ~{coeffs[0]:,.0f} gas/level")
    print(f"  Base gas (min observed): {base_gas:,}")

    # Plot
    fig, ax = plt.subplots(figsize=(10, 6))
    ax.scatter(unique_depths, mean_gas, s=40, color="coral", zorder=3,
               label="Mean gas per depth bin")
    for d, g, c in zip(unique_depths, mean_gas, counts):
        ax.annotate(f"n={c}", (d, g), textcoords="offset points",
                    xytext=(0, 8), ha="center", fontsize=7, color="gray")
    depth_range = np.linspace(0, max(unique_depths) + 2, 100)
    ax.plot(depth_range, poly(depth_range), "--", color="green", linewidth=1.5,
            label=f"Linear (R²={r2:.3f}): {coeffs[0]:,.0f} gas/level")
    ax.set_xlabel("Estimated Tree Depth Traversed")
    ax.set_ylabel("Gas Used")
    ax.set_title(f"{label} — Gas vs Tree Depth")
    ax.legend()
    ax.grid(True, alpha=0.3)

    plt.tight_layout()
    out_path = args.csv_file.replace(".csv", "_plot.png")
    plt.savefig(out_path, dpi=150)
    print(f"\nPlot saved to: {out_path}")
    plt.show()


if __name__ == "__main__":
    main()
