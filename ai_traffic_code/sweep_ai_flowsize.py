#!/usr/bin/env python3
"""
Sweep AI all-to-all flow size x LB algorithm.

Unlike the paper's storage-CDF traffic, one all_to_all run produces flows of
a SINGLE size (see collective_traffic_gen.py). So a "vary flow size" x-axis
means one full ns-3 run per (flow_size, lb) pair -- this script automates
that sweep and records the resulting config_ID for each combination, so a
later step (plot_ai_flowsize.py) can pull each run's avg FCT slowdown and
plot it against flow size, one line per LB algorithm.

Run this from the ns-3 root directory (same convention as run_AI.py).

Example:
    python3 sweep_ai_flowsize.py \\
        --topo fat_k8_100G_OS2 --bw 100 --pfc 1 --irn 0 \\
        --ai_n_gpus 128 --ai_repeats 1 --simul_time 0.15 \\
        --sizes 256 1024 4096 16384 65536 262144 1048576 4194304 \\
        --lbs fecmp letflow conga conweave \\
        --out sweep_results.csv
"""
import argparse
import csv
import re
import subprocess
import sys


def run_one(lb, size_bytes, args):
    cmd = [
        "python3", "run_AI.py",
        "--lb", lb,
        "--pfc", str(args.pfc),
        "--irn", str(args.irn),
        "--topo", args.topo,
        "--bw", str(args.bw),
        "--simul_time", str(args.simul_time),
        "--ai_mode", "all_to_all",
        "--ai_n_gpus", str(args.ai_n_gpus),
        "--ai_flow_size_bytes", str(size_bytes),
        "--ai_margin", str(args.ai_margin),
        "--ai_repeats", str(args.ai_repeats),
        "--ai_gap", str(args.ai_gap),
    ]
    print(f"\n=== lb={lb}  flow_size={size_bytes}B ===")
    print(" ".join(cmd))
    proc = subprocess.run(cmd, capture_output=True, text=True)
    print(proc.stdout[-4000:])  # tail, these logs can be long
    if proc.returncode != 0:
        print(proc.stderr[-4000:], file=sys.stderr)
        raise RuntimeError(f"run_AI.py failed (exit {proc.returncode}) for "
                            f"lb={lb} size={size_bytes}. See stderr above.")
    m = re.search(r"CONFIG_ID=(\d+)", proc.stdout)
    if not m:
        raise RuntimeError(
            f"Could not find CONFIG_ID in run_AI.py's stdout for lb={lb} "
            f"size={size_bytes}. Make sure you're using the patched run_AI.py "
            f"that prints 'CONFIG_ID=<id>' right after generating it.")
    return m.group(1)


def main():
    p = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--topo", default="leaf_spine_128_100G_OS2")
    p.add_argument("--bw", type=int, default=100)
    p.add_argument("--pfc", type=int, default=1, help="1=lossless RDMA (PFC on, IRN off)")
    p.add_argument("--irn", type=int, default=0, help="1=IRN RDMA (PFC off, IRN on)")
    p.add_argument("--simul_time", default="0.05",
                   help="floor on sim time; run_AI.py auto-extends it to cover "
                        "the AI schedule's real duration if this is too short")
    p.add_argument("--ai_n_gpus", type=int, default=128)
    p.add_argument("--ai_repeats", type=int, default=1,
                   help="1 = a single training-step's worth of all_to_all traffic per data "
                        "point (recommended for a flow-size sweep -- each round already gives "
                        "n*(n-1) same-size flows, plenty of samples; repeats>1 just replays the "
                        "identical pattern later in time without adding new information)")
    p.add_argument("--ai_margin", default="1.0",
                    help="no effect on correctness for this script's all_to_all + "
                         "--ai_repeats 1 sweep (see collective_traffic_gen.py's MARGIN NOTE); "
                         "left as a passthrough only in case you set --ai_repeats > 1. Control "
                         "drain headroom via --simul_time instead.")
    p.add_argument("--ai_gap", default="0.0005")
    p.add_argument("--sizes", type=int, nargs="+", required=True,
                   help="target flow (chunk) sizes in bytes, e.g. 256 1024 4096 ...")
    p.add_argument("--lbs", nargs="+", default=["fecmp", "letflow", "conga", "conweave"])
    p.add_argument("--out", default="sweep_results.csv")
    args = p.parse_args()

    rows = []
    for size_bytes in args.sizes:
        for lb in args.lbs:
            config_id = run_one(lb, size_bytes, args)
            print(f"--> config_ID = {config_id}")
            rows.append({"lb": lb, "flow_size_bytes": size_bytes, "config_id": config_id,
                         "pfc": args.pfc, "irn": args.irn, "topo": args.topo,
                         "ai_n_gpus": args.ai_n_gpus, "ai_repeats": args.ai_repeats,
                         "ai_margin": args.ai_margin})

    with open(args.out, "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=["lb", "flow_size_bytes", "config_id", "pfc", "irn",
                                                "topo", "ai_n_gpus", "ai_repeats", "ai_margin"])
        writer.writeheader()
        writer.writerows(rows)
    print(f"\nWrote {len(rows)} run records to {args.out}")
    print("Next: python3 plot_ai_flowsize.py --results", args.out)


if __name__ == "__main__":
    main()
