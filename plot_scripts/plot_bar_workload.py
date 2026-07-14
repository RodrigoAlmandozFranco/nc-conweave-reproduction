"""
This script processes NS-3 simulation results to evaluate the performance of 
various load balancing schemes under different workloads and topologies. 

It calculates the 99th percentile (p99) Flow Completion Time (FCT) Slowdown, 
segregating the results into "short" and "long" messages based on a byte threshold,
and generates grouped bar charts for analysis.
"""

#!/usr/bin/python3

import os
import argparse
import matplotlib.pyplot as plt
import numpy as np
from collections import defaultdict

# Decoding dictionaries
cc_modes = {1: "dcqcn", 3: "hp", 7: "timely", 8: "dctcp"}
lb_modes = {0: "ECMP", 2: "DRILL", 3: "Conga", 6: "LetFlow", 9: "ConWeave"}

# Colors and styles
colors = {'ECMP': '#4C72B0', 'Conga': '#55A868', 'LetFlow': '#F5964F', 'ConWeave': '#C44E52', 'DRILL': '#8172B2'}
hatches = {'ECMP': '', 'Conga': '/', 'LetFlow': 'O', 'ConWeave': '*', 'DRILL': '\\'}

# if we have less than 30 samples, p99 is not trustworthy, so we flag it on the chart
MIN_TRUSTED_SAMPLES = 30


def getFilePath():
    return os.path.dirname(os.path.realpath(__file__))


def get_p99_slowdown_raw(filepath, size_min, size_max):
    """
    Calculates the p99 slowdown directly from the raw FCT logs for
    messages with size_min < size <= size_max. Returns (p99, n_samples) so
    the caller can judge whether the percentile is trustworthy.
    """

    if not os.path.exists(filepath):
        return 0.0, 0

    slowdowns = []
    with open(filepath, 'r') as f:
        for line in f:
            parts = line.strip().split()
            # Raw FCT file format: sip, dip, sport, dport, size, start_time, duration, ideal_fct
            if len(parts) >= 8:
                try:
                    size = float(parts[4])
                    actual_fct = float(parts[6])
                    ideal_fct = float(parts[7])

                    # only keep flows in our size bucket
                    if size_min < size <= size_max:
                        slow = actual_fct / ideal_fct
                        # clamp to 1.0 to correct minor simulation floating-point anomalies
                        if slow < 1.0:
                            slow = 1.0
                        slowdowns.append(slow)
                except ValueError:
                    continue

    if not slowdowns:
        return 0.0, 0

    # sort the array to find the 99th percentile index
    slowdowns.sort()
    idx = int(len(slowdowns) * 0.99)
    if idx >= len(slowdowns):
        idx = len(slowdowns) - 1

    return slowdowns[idx], len(slowdowns)


def make_chart(results, sample_counts, msg_class, threshold, fig_dir_path,
               topo_short, target_load, ylabel_suffix):
    found_workloads = list(results.keys())
    desired_fcs = ["Lossless", "IRN"]

    if not found_workloads:
        print(f"No valid {msg_class} data to plot.")
        return

    categories = []
    plot_data = {p: [] for p in lb_modes.values()}
    plot_samples = {p: [] for p in lb_modes.values()}

    for w in found_workloads:
        for fc in desired_fcs:
            if fc in results[w]:
                categories.append(f"{fc}\n{w}")
                for p in lb_modes.values():
                    plot_data[p].append(results[w][fc].get(p, 0.0))
                    plot_samples[p].append(sample_counts[w][fc].get(p, 0))

    active_protocols = [p for p in lb_modes.values() if sum(plot_data[p]) > 0]

    x = np.arange(len(categories))
    width = 0.8 / len(active_protocols)
    offsets = np.linspace(-(len(active_protocols) - 1) / 2, (len(active_protocols) - 1) / 2, len(active_protocols))

    fig_width = max(8, len(categories) * 2.5)
    fig, ax = plt.subplots(figsize=(fig_width, 5))

    # draw bars
    for i, p in enumerate(active_protocols):
        ax.bar(x + offsets[i] * width, plot_data[p], width,
               label=p, color=colors[p], hatch=hatches[p], edgecolor='black')
        # flag any bar built from too few samples directly on the chart
        for j, (val, n) in enumerate(zip(plot_data[p], plot_samples[p])):
            if val > 0 and n < MIN_TRUSTED_SAMPLES:
                ax.text(x[j] + offsets[i] * width, val, f"n={n}",
                        ha='center', va='bottom', fontsize=7, color='red', rotation=90)

    ax.set_ylabel(f'p99 FCT Slowdown ({ylabel_suffix})', fontsize=12)
    ax.set_title(f'ConWeave Workload Sensitivity ({topo_short}, {target_load}% Load, {msg_class})',
                 fontsize=14, fontweight='bold')
    ax.set_xticks(x)
    ax.set_xticklabels(categories, fontsize=11)

    ax.legend(loc='upper left', fontsize=11, ncol=len(active_protocols) // 2 + 1)
    ax.grid(axis='y', linestyle='--', alpha=0.7)
    plt.tight_layout()

    fig_name = os.path.join(fig_dir_path, f"BarChart_Dynamic_Load{target_load}_{topo_short}_{msg_class}.pdf")
    plt.savefig(fig_name)
    plt.close(fig)
    print(f"{msg_class.capitalize()} chart saved: {fig_name}")


def main():
    parser = argparse.ArgumentParser(description="Cross-workload p99 FCT slowdown, short and long messages")
    parser.add_argument("--topo", default="leaf_spine_128_100G_OS2",
                        help="topology string to filter .history by")
    parser.add_argument("--load", default="50", help="netload value to filter .history by")
    parser.add_argument("--threshold", type=float, default=100000,
                        help="short/long boundary in bytes (default: 100000, ~1 BDP on leaf-spine)")
    args = parser.parse_args()

    file_dir = getFilePath()
    history_file = os.path.join(file_dir, "../mix/.history")
    output_dir = os.path.join(file_dir, "../mix/output")

    TARGET_TOPO = args.topo
    TARGET_LOAD = args.load
    THRESHOLD = args.threshold

    results_short = defaultdict(lambda: defaultdict(dict))
    results_long = defaultdict(lambda: defaultdict(dict))
    samples_short = defaultdict(lambda: defaultdict(dict))
    samples_long = defaultdict(lambda: defaultdict(dict))

    if not os.path.exists(history_file):
        print(f"Error: File {history_file} not found. Check your paths!")
        return

    seen_topos = set()
    missing = []

    with open(history_file, "r") as f:
        for line in f:
            parts_probe = line.strip().split(',')
            if len(parts_probe) > 16:
                seen_topos.add(parts_probe[13])

            # find lines matching our target topo and load
            if TARGET_TOPO in line and f",{TARGET_LOAD}," in line:
                parts = line.strip().split(',')
                config_id = parts[1]
                lb_mode = lb_modes.get(int(parts[3]), "Unknown")

                fc_tuple = (int(parts[9]), int(parts[10]))
                if fc_tuple == (1, 0):
                    fc = "Lossless"
                elif fc_tuple == (0, 1):
                    fc = "IRN"
                else:
                    continue

                workload = parts[15]

                # check if output file actually exists
                raw_fct_file = os.path.join(output_dir, config_id, f"{config_id}_out_fct.txt")
                if not os.path.exists(raw_fct_file) or os.path.getsize(raw_fct_file) == 0:
                    missing.append((config_id, workload, fc, lb_mode))
                    continue

                # get p99 for both buckets
                p99_short, n_short = get_p99_slowdown_raw(raw_fct_file, 0, THRESHOLD)
                p99_long, n_long = get_p99_slowdown_raw(raw_fct_file, THRESHOLD, float('inf'))

                if p99_short > 0:
                    results_short[workload][fc][lb_mode] = p99_short
                    samples_short[workload][fc][lb_mode] = n_short
                if p99_long > 0:
                    results_long[workload][fc][lb_mode] = p99_long
                    samples_long[workload][fc][lb_mode] = n_long

                # print exact results to console
                flag_short = "  ** LOW SAMPLE COUNT **" if 0 < n_short < MIN_TRUSTED_SAMPLES else ""
                flag_long = "  ** LOW SAMPLE COUNT **" if 0 < n_long < MIN_TRUSTED_SAMPLES else ""
                print(f"{workload:15s} {fc:9s} {lb_mode:8s}  "
                      f"short: p99={p99_short:.3f} n={n_short}{flag_short}   "
                      f"long: p99={p99_long:.3f} n={n_long}{flag_long}")

    # warn about missing logs at the end
    if missing:
        print(f"\nNOTE: {len(missing)} config(s) have no/empty _out_fct.txt, excluded:")
        for config_id, workload, fc, lb_mode in missing:
            print(f"  - {config_id}  ({workload}, {fc}, {lb_mode})")

    if not results_short and not results_long:
        print(f"\nNo valid data found for topo='{TARGET_TOPO}', load='{TARGET_LOAD}'.")
        print(f"Topologies present in {history_file}: {sorted(seen_topos)}")
        return

    fig_dir_path = os.path.join(file_dir, "figures")
    os.makedirs(fig_dir_path, exist_ok=True)
    topo_short = TARGET_TOPO.split("_")[0]

    # plot short messages
    make_chart(results_short, samples_short, "short", THRESHOLD, fig_dir_path,
               topo_short, TARGET_LOAD, f"Msgs \u2264{int(THRESHOLD/1000)}KB")
    # plot long messages
    make_chart(results_long, samples_long, "long", THRESHOLD, fig_dir_path,
               topo_short, TARGET_LOAD, f"Msgs >{int(THRESHOLD/1000)}KB")


if __name__ == "__main__":
    main()