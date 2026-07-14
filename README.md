# ConWeave Reproduction & Extension

**Course:** Network Computing — Politecnico di Milano  
**Authors:** Rodrigo Almandoz Franco, Mattia Brandi

This project reproduces and extends the experiments from:

> Cha Hwan Song, Xin Zhe Khooi, Raj Joshi, Inho Choi, Jialin Li, Mun Choon Chan. 2023. **Network Load Balancing with In-network Reordering Support for RDMA**. In Proceedings of the ACM SIGCOMM 2023 Conference (ACM SIGCOMM '23), September 10–14, 2023, New York, NY, USA. ACM, New York, NY, USA.

## Repository structure

```
.
├── report/                     # Report source
│   ├── nc_lab_report.md        # Markdown source of the report
│   └── figures/                # Figures embedded in the report
├── figures/                    # Experiment output plots (PDF)
├── plot_scripts/               # Additional plot scripts used
├── ai_traffic_code/            # All code for the AI traffic experiment
├── new_workloads/              # Modified CDFs
├── Almandoz_Brandi_report.pdf  # Final Report
└── README.md                   # This file
```

## Report contents

The report reproduces the paper's evaluation of ConWeave against fecmp,
letflow, and conga across leaf-spine and fat-tree topologies, under both PFC
(lossless) and IRN flow control. Chapter 5 additionally covers topology
sensitivity (leaf-spine vs. fat-tree k=8), workload sensitivity and a novel experiment evaluating
the same LB schemes under AI all-to-all collective traffic.

## Reproducing the results

- For the paper's original CDF-based experiments, see the upstream ConWeave
  ns-3 simulator setup and run scripts.
- For the AI all-to-all traffic experiment, see
  [`ai_traffic_code/README.md`](ai_traffic_code/README.md).