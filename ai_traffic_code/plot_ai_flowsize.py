#!/usr/bin/env python3
"""
Plot Avg/P99 FCT Slowdown vs Flow Size for AI all-to-all traffic, one line
per LB algorithm -- the AI-traffic counterpart of the paper's storage-CDF
plot.
 
Each row in sweep_results.csv (from sweep_ai_flowsize.py) is one full ns-3
run at a single fixed flow size. Since every flow in a run is the same
size by design, this script just plots that run's own avg/p99 slowdown as
one point -- no re-bucketing of a distribution, unlike fctAnalysis.py.
"""
import argparse
import csv
import os
import re
import sys

import numpy as np

# --- FCT column layout (0-indexed). Adjust if --sniff shows something else. ---
COL_SIZE = 4
COL_START_NS = 5
COL_FCT_NS = 6
COL_STANDALONE_FCT_NS = 7
MIN_COLS_REQUIRED = 8

# --- Visual style matched to the reference AliStorage2019 figure ---
LB_STYLE = {
    "fecmp":    dict(color="#2ca02c", linestyle="-",  marker="", label="fecmp"),
    "letflow":  dict(color="#9467bd", linestyle=":",  marker="", label="letflow"),
    "conga":    dict(color="#1f77b4", linestyle="--", marker="", label="conga"),
    "conweave": dict(color="#ff7f0e", linestyle="-.", marker="", label="conweave"),
    "drill":    dict(color="#7f7f7f", linestyle="-",  marker="", label="drill"),
}
LB_ORDER = ["fecmp", "letflow", "conga", "conweave", "drill"]


def humanize_bytes(n):
    if n >= 1_000_000:
        v = n / 1_000_000
        return f"{v:.1f}M" if v != int(v) else f"{int(v)}M"
    if n >= 1_000:
        v = n / 1_000
        return f"{v:.1f}K" if v != int(v) else f"{int(v)}K"
    return str(n)


def parse_flowgen_window(config_path):
    """Read FLOWGEN_START_TIME/STOP_TIME from config.txt -> (begin_ns, end_ns)
    trim window.
 
    begin_ns = exactly FLOWGEN_START_TIME, with NO warmup slack added.
    (CDF background traffic gets +5ms warmup trim to skip ramp-up, but AI
    all-to-all flows all launch simultaneously at FLOWGEN_START_TIME --
    adding slack here would exclude 100% of flows, not just a transient.)
 
    end_ns = FLOWGEN_STOP_TIME + 50ms cold-finish slack, so the last flows
    aren't cut off right at the stop time."""
    start_s = stop_s = None
    with open(config_path) as f:
        for line in f:
            if line.startswith("FLOWGEN_START_TIME"):
                start_s = float(line.split()[1])
            elif line.startswith("FLOWGEN_STOP_TIME"):
                stop_s = float(line.split()[1])
    if start_s is None or stop_s is None:
        raise ValueError(f"Could not find FLOWGEN_START_TIME/STOP_TIME in {config_path}")
    begin_ns = int(start_s * 1e9)
    end_ns = int(stop_s * 1e9) + int(0.05 * 1e9)
    return begin_ns, end_ns


def sniff(fct_path):
    print(f"--- sniffing {fct_path} ---")
    with open(fct_path) as f:
        lines = [next(f) for _ in range(min(5, sum(1 for _ in open(fct_path))))]
    for i, line in enumerate(lines):
        parts = line.split()
        print(f"row {i}: {len(parts)} columns -> {parts}")


def slowdown_stats_for_run(run_dir, config_id, expected_flows=None):
    """Loads one run's FCT file and returns (avg_slowdown, p99_slowdown,
    n_flows). Both stats come from the same trimmed slowdown array in a
    single pass -- no need to re-load or re-trim the file per statistic."""
    fct_path = os.path.join(run_dir, f"{config_id}_out_fct.txt")
    config_path = os.path.join(run_dir, "config.txt")
    if not os.path.exists(fct_path):
        raise FileNotFoundError(f"{fct_path} not found -- did the ns-3 run for "
                                 f"config_ID {config_id} actually complete? Check "
                                 f"{run_dir}/config.log")
    data = np.loadtxt(fct_path)
    if data.ndim == 1:
        data = data.reshape(1, -1)
    if data.shape[1] < MIN_COLS_REQUIRED:
        raise ValueError(f"{fct_path} has {data.shape[1]} columns, expected >= "
                          f"{MIN_COLS_REQUIRED}. Run with --sniff and fix the COL_* "
                          f"constants at the top of this script.")
    if expected_flows is not None and data.shape[0] < expected_flows:
        print(f"WARNING: {fct_path} has only {data.shape[0]}/{expected_flows} flows -- "
              f"some flows never finished (qp_finish() only fires on completion, so "
              f"missing flows are silently dropped from the average, not counted with a "
              f"high slowdown). This means --simul_time was too small for this run to "
              f"fully drain under real congestion.",
              file=sys.stderr)
    begin_ns, end_ns = parse_flowgen_window(config_path)
    start = data[:, COL_START_NS]
    mask = (start >= begin_ns) & (start <= end_ns)
    trimmed = data[mask]
    if trimmed.shape[0] == 0:
        raise ValueError(f"No flows in {fct_path} fell inside the trim window "
                          f"[{begin_ns}, {end_ns}] ns -- window or column mapping is "
                          f"probably wrong for this run.")
    slowdown = trimmed[:, COL_FCT_NS] / trimmed[:, COL_STANDALONE_FCT_NS]
    avg_sd = float(np.mean(slowdown))
    p99_sd = float(np.percentile(slowdown, 99))
    return avg_sd, p99_sd, trimmed.shape[0]


def main():
    p = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--results", required=True, help="sweep_results.csv from sweep_ai_flowsize.py")
    p.add_argument("--dir", default=".", help="ns-3 root directory (contains mix/output/)")
    p.add_argument("--out-avg", default="ai_flowsize_slowdown_avg.png",
                   help="output path for the average-slowdown plot")
    p.add_argument("--out-p99", default="ai_flowsize_slowdown_p99.png",
                   help="output path for the p99-slowdown plot")
    p.add_argument("--title-avg", default="Avg FCT Slowdown vs Flow Size (AI all-to-all traffic)")
    p.add_argument("--title-p99", default="P99 FCT Slowdown vs Flow Size (AI all-to-all traffic)")
    p.add_argument("--sniff", action="store_true",
                   help="print raw column layout of each run's FCT file and exit, "
                        "without computing/plotting anything")
    args = p.parse_args()

    with open(args.results) as f:
        rows = list(csv.DictReader(f))
    if not rows:
        sys.exit(f"ERROR: {args.results} has no rows.")

    if args.sniff:
        seen = set()
        for r in rows:
            run_dir = os.path.join(args.dir, "mix", "output", r["config_id"])
            fct_path = os.path.join(run_dir, f"{r['config_id']}_out_fct.txt")
            if fct_path not in seen and os.path.exists(fct_path):
                sniff(fct_path)
                seen.add(fct_path)
        return

    # lb -> {flow_size_bytes: (avg_slowdown, p99_slowdown)}
    results = {}
    for r in rows:
        lb = r["lb"]
        size = int(r["flow_size_bytes"])
        config_id = r["config_id"]
        run_dir = os.path.join(args.dir, "mix", "output", config_id)
        expected_flows = None
        if "ai_n_gpus" in r and "ai_repeats" in r:
            n = int(r["ai_n_gpus"])
            reps = int(r["ai_repeats"])
            expected_flows = n * (n - 1) * reps
        avg_sd, p99_sd, n_flows = slowdown_stats_for_run(run_dir, config_id, expected_flows)
        results.setdefault(lb, {})[size] = (avg_sd, p99_sd)
        print(f"lb={lb:10s} size={humanize_bytes(size):>7s} config_id={config_id}  "
              f"avg_slowdown={avg_sd:.3f}  p99_slowdown={p99_sd:.3f}  (n={n_flows} flows"
              f"{f'/{expected_flows} expected' if expected_flows else ''})")

    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    def make_plot(stat_index, ylabel, title, out_path):
        """stat_index: 0 for avg, 1 for p99 -- selects which element of the
        (avg_sd, p99_sd) tuple each point plots."""
        fig, ax = plt.subplots(figsize=(7, 5))
        for lb in LB_ORDER:
            if lb not in results:
                continue
            sizes = sorted(results[lb].keys())
            values = [results[lb][s][stat_index] for s in sizes]
            style = LB_STYLE.get(lb, dict(color=None, linestyle="-", marker="o", label=lb))
            ax.plot(sizes, values, linewidth=2.5, markersize=4, **style)

        ax.set_xscale("log")
        ax.set_xlabel("Flow Size (Bytes)", fontsize=13)
        ax.set_ylabel(ylabel, fontsize=13)
        ax.set_title(title, fontsize=13, fontweight="bold")
        ax.grid(True, which="both", linestyle="-", alpha=0.3)
        ax.legend(loc="upper left", ncol=2, frameon=False, fontsize=11)

        all_sizes = sorted({s for d in results.values() for s in d.keys()})
        ax.set_xticks(all_sizes)
        ax.set_xticklabels([humanize_bytes(s) for s in all_sizes], rotation=45)

        fig.tight_layout()
        fig.savefig(out_path, dpi=150)
        plt.close(fig)
        print(f"Saved plot to {out_path}")

    make_plot(0, "Avg FCT Slowdown", args.title_avg, args.out_avg)
    make_plot(1, "P99 FCT Slowdown", args.title_p99, args.out_p99)


if __name__ == "__main__":
    main()