# AI All-to-All Traffic Experiment

This pipeline extends the ConWeave ns-3 simulator with a synthetic AI
distributed-training workload (all-to-all collective communication), used to
study FCT slowdown vs. flow size across load-balancing schemes (fecmp,
letflow, conga, conweave).

## File overview

- **`collective_traffic_gen.py`** — Generates the AI collective traffic flow
  file (ring all-reduce or all-to-all) and a `.meta.json` sidecar describing
  the schedule's real duration. For all-to-all, every node sends a
  same-sized chunk to every other node (n*(n-1) flows), unlike the paper's
  random CDF-based traffic.

- **`run_AI.py`** — Runs a single ns-3 simulation for one (LB algorithm,
  flow size) configuration. Calls `collective_traffic_gen.py` to build the
  flow file, auto-extends `--simul_time` if the AI schedule needs more time
  than requested, launches the ns-3 simulation, and runs FCT/queue analysis.
  Prints `CONFIG_ID=<id>` so downstream scripts can track the run.

- **`sweep_ai_flowsize.py`** — Automates a sweep of `run_AI.py` over multiple
  flow sizes x LB algorithms (one full ns-3 run per combination), and
  records each run's `config_id` in a CSV.

- **`autorun_ai_flow.sh`** — Convenience wrapper that runs
  `sweep_ai_flowsize.py` twice on a fixed topology: once in lossless mode
  (PFC on, IRN off) and once in IRN mode (PFC off, IRN on), across 4 flow
  sizes and all 4 LB algorithms.

- **`plot_ai_flowsize.py`** — Reads a sweep's results CSV, computes avg/P99
  FCT slowdown per run, and plots both against flow size (one line per LB
  algorithm), producing the AI-traffic counterpart of the paper's
  storage-CDF slowdown plot.

## Quickstart

**File placement** (from the ns-3.19 root):

```
ns-3.19/
├── run_AI.py
├── sweep_ai_flowsize.py
├── autorun_ai_flow.sh
├── plot_ai_flowsize.py
└── traffic_gen/
    └── collective_traffic_gen.py
```

**1. Run the sweep**

From the `ns-3.19` root directory:

```bash
chmod +x autorun_ai_flow.sh
./autorun_ai_flow.sh
```

This runs both the lossless (PFC) and IRN sweeps in sequence. After each of
the two sweeps completes, a results CSV is created directly in the
`ns-3.19` root directory:

- `sweep_results_lossless.csv`
- `sweep_results_irn.csv`

**2. Plot the results**

```bash
python3 plot_ai_flowsize.py --results sweep_results_irn.csv \
    --out-avg analysis/figures/ai_avg_irn.png \
    --out-p99 analysis/figures/ai_p99_irn.png
```

Repeat with `sweep_results_lossless.csv` for the lossless variant.
