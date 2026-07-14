# Replicating: "Network Load Balancing with In-network Reordering Support for RDMA"

**Team Members:**  
Rodrigo ALMANDOZ FRANCO (rodrigo.almandoz@mail.polimi.it)     
Mattia BRANDI (mattia.brandi@mail.polimi.it)

---

**Source Paper:** Cha Hwan Song, Xin Zhe Khooi, Raj Joshi, Inho Choi, Jialin Li, Mun Choon Chan. 2023. **Network Load Balancing with In-network Reordering Support for RDMA**. In Proceedings of the ACM SIGCOMM 2023 Conference (ACM SIGCOMM '23), September 10–14, 2023, New York, NY, USA. ACM, New York, NY, USA.


**Project:** https://github.com/RodrigoAlmandozFranco/nc-conweave-reproduction

---

# 1. Introduction

**Remote Direct Memory Access (RDMA)** is a mechanism allowing direct access to the memory of remote systems bypassing the kernel stack. Since it runs over Ethernet, particularly via RoCEv2, it is increasingly deployed in modern datacenter networks for its low-latency performance and its ability to offload network I/O responsibilities from the CPU onto RDMA network interface cards (RNICs). 
Moreover, in these highly redundant, multi-path environments (such as leaf-spine topologies), network load balancing is crucial to optimize the utilization of the available network bandwidth.

Numerous advanced load balancing algorithms, such as Conga, LetFlow, have been developed to improve the non optimal ECMP, but they were fundamentally designed for TCP and operate poorly when applied directly to RDMA. The paper identifies **two** primary causes for this incompatibility:

- **RDMA Traffic Characteristics**: Unlike TCP, which transmits in bursts and naturally creates inactive time gaps, RDMA performs hardware-based packet pacing per connection. This rate shaping results in a continuous packet stream that lacks sufficiently large time gaps, drastically reducing the opportunities for flowlet-based load balancers to reroute traffic.

- **Out-of-Order Packets**: Inheriting the design assumptions of lossless InfiniBand networks, RoCEv2 assumes in-order packet delivery. When an RNIC receives a packet out-of-order, it immediately interprets it as a sign of packet loss due to network congestion. This triggers an unnecessary retransmission mechanism and slows down the sender rate, leading to severe degradation in Flow Completion Time (FCT) and overall network utilization.

To address these fundamental limitations, the authors introduce **ConWeave (Congestion Weaving)**, a load balancing framework explicitly designed for RDMA. The central hypothesis of the paper is that it is possible to perform **fine granularity rerouting** to optimize path utilization while transparently **masking the effect of out-of-order packet arrivals** in the network, without requiring **any modifications** to the end-host RNICs or applications.

ConWeave achieves this by **distributing logic** across **Top-of-Rack (ToR) programmable switches**. The source ToR performs **continuous RTT monitoring** to make better rerouting decisions when congestion is detected. Crucially, the destination ToR utilizes data-plane primitives, such as **queue pausing and resuming features** of modern programmable switches, to **hold out-of-order packets and execute in-network packet reordering** before delivering the traffic to the destination host.

The objective of this report is to evaluate and reproduce the experimental findings of the ConWeave framework. Specifically, we aim to verify the paper's claims that ConWeave successfully resolves the trade-off between reroute granularity and packet reordering, ultimately yielding significant reductions in both average and tail (99th-percentile) FCTs under varying network loads and flow control configurations (lossless RDMA and IRN RDMA).

# 2. Selected Result

The paper evaluates ConWeave across various topologies and workloads. In this section we present the selected paper's results and the reasons that have led us to reproduce exactly those figures.

## 2.1. Validating FCT Reduction Across Transport Mechanisms (Figures 12 and 13)

Selected Data: Average and 99th-percentile (p99) Flow Completion Time (FCT) slowdown versus flow size for the AliCloud Storage workload at 50% and 80% average network loads, under Lossless RDMA (Figure 12) and IRN RDMA (Figure 13).

We chose those figures since FCT slowdown is the primary application-level metric used to measure network performance. 

Analyzing these figures jointly validates the paper's core claim that ConWeave's active path switching and in-network reordering drastically reduce average and tail FCTs. It proves the framework scales effectively with network contention (50% to 80% load) and works across both strict legacy environments (Lossless with PFC/Go-Back-N) and modern ones (IRN with Selective-Repeat).

## 2.2. Mechanism Validation: Load Balancing Efficiency (Figure 14)

Selected Data: Cumulative Distribution Function (CDF) of the throughput imbalance across ToR uplinks for the AliCloud Storage workload under IRN RDMA at 50% and 80% loads.

While Figures 12 and 13 show that FCT improves, Figure 14 explains why it improves. Throughput imbalance (calculated as the maximum minus minimum throughput divided by the average) quantifies how effectively a scheme spreads traffic across available paths. By reproducing this figure, we validate the claim that ConWeave's continuous RTT monitoring achieves near-optimal load distribution, overcoming the limitations of opportunistic flowlet-switching algorithms which struggle to find inactive time gaps in RDMA streams.

## 2.3. Hardware Resource Feasibility (Figure 16)

Selected Data: Total queue memory overhead per switch for both Lossless and IRN RDMA at 50% and 80% loads.

ConWeave's architecture relies on pausing data-plane FIFO queues in the destination ToR's data plane to hold out-of-order packets, introducing a risk of switch buffer exhaustion. Tracking this metric confirms the practical viability of the framework, verifying the authors' claim that the required stateful memory remains a small fraction of the SRAM available on programmable ASICs (e.g., Intel Tofino 2)

## 2.4. Workload Generalizability (Figures 23 points a,b and 24 points a,b)

Selected Data: Average and p99 FCT slowdown for the Meta Hadoop workload under Lossless RDMA (at 50% load). Average and p99 FCT slowdown for the Meta Hadoop workload under IRN RDMA (at 50% load).

Evaluating a load balancer on a single workload can mask edge-case failures. The Meta Hadoop workload has a distinctly different distribution compared to AliCloud Storage, characterized by a massive proportion of highly concurrent, short-lived, small flows. Because smaller flows naturally offer fewer flowlet boundaries, they present a worst-case scenario for traditional schemes. Reproducing these figures at a 50% baseline load confirms that ConWeave's rerouting remains robust, proving the algorithm's generalizability across diverse datacenter traffic patterns.

# 3. Environment Setup

**Hardware Environment**
 
Two machines were used independently by the two team members:
 
| | Member 1 | Member 2 |
|---|---|---|
| CPU | Apple M4 (10 cores) | Intel Core i7-10510U (4 cores / 8 threads) |
| RAM | 16 GB | 16 GB |
| OS | macOS (Apple Silicon, ARM64) | Windows 11 (64-bit), via WSL 2 |
| Virtualization | Docker Desktop (native) | Docker Desktop (via WSL 2 VM) |
| Deployment | Local laptop, no cloud resources | Local laptop, no cloud resources |
 
**Software Environment**
 
- **Container:** Ubuntu 20.04, built from the `conweave-ns3` repository's own Dockerfile
- **Simulator:** `ns-3.19` (from `ns-allinone-3.19`), with the repository patched `ns-3.19` directory, built via `waf configure --build-profile=optimized && waf`.
- **Compiler:** `gcc`/`g++` as provided by the Ubuntu 20.04 base image.
- **Paper artifact used:** Yes — [conweave-ns3](https://github.com/conweave-project/conweave-ns3), cloned from the repository's default branch. Modified in several places, detailed below.
- **Note on Member 1's platform:** since Apple Silicon (ARM64) does not natively match the Dockerfile's `ubuntu:20.04` image (built for x86-64), the build was run under Docker's `--platform=linux/amd64` emulation.

**Configuration Parameters**
 
- **Topology:** **leaf_spine_128_100G_OS2** and **fat_k8_100G_OS2**
- **Workloads:** **AliStorage2019** as the primary baseline; **FbHdp2015**, **mining** and **search** for the topology and  workload sensitivity exploration (Section 5.1, 5.2); a custom CDF **ai_training** and **collective_traffic_gen.py** that generates AI distributed traffic (Section 5.3).
- **Network load:** 50% and 80% average network load
- **RDMA modes:** Lossless (**--pfc 1 --irn 0**) and IRN (**--pfc 0 --irn 1**).
- **Congestion control:** **dcqcn** (default), matching the paper's primary CC scheme.
- **Runtime:** **--simul_time 0.1** (0.1 simulated seconds) for all experiments, except for the AI experiment.
- **Other parameters:** left at repository defaults (**--buffer 9 MB, --bw 100 Gbps**).

**Deviations from the Original Setup**
 
- **Hardware scale:** some paper's results come from a physical Tofino2 testbed; our results are **exclusively NS-3 simulation-based**.
- **Sequential runs only:** parallel runs have been tried, but they exceeded available RAM on both machines (processes killed by OOM). This increased wall-clock time substantially, but improved reliability. See Section 4.2 for further details.

# 4. Experiment Result

## 4.1. Experiment Setup and Procedure

**Execution procedure:** we followed the setup and run instructions provided
in the **conweave-ns3** artifact's README to drive the simulator on a
**leaf-spine topology** (leaf_spine_128_100G_OS2: 128 hosts, 100G links, 2
spine uplinks-per-leaf oversubscription), adjusting **configuration parameters**
(topology, flow control mode, load target) as needed while keeping the
overall run structure the README describes. Each load balancing scheme,
flow-ECMP (fecmp), Conga, LetFlow, and ConWeave, was run as a separate
configuration at a fixed average load, using the same generated traffic and flow size distribution across all runs at a given
load point so that only the load balancing algorithm varied between them.
 
**Measurement method.** For each completed flow we computed its **FCT slowdown**,
defined as the ratio of the flow's measured completion time to its ideal
completion time on an unloaded network (the same metric used in the original
paper). Flows were grouped into size buckets (0 – ~2 MB, following the
paper's bucketing) and we report the arithmetic mean and 99th-percentile
slowdown per bucket, using the artifact's built-in analysis output.
 
**Number of runs and statistical treatment.** Each (load balancer x netload x flow
control) configuration was run once; we report the mean/p99 FCT slowdown
per flow-size bucket for that single run.
Each presented plot contains 4 runs.


## 4.2. Debugging Notes

While the conweave-ns3 artifact's README provided a working starting point, we encountered several practical issues over the course of running the full sweep of schemes, load points, and flow-control modes, and this section documents the more significant ones.

**Out-of-memory kills under parallel execution.** We initially followed the repository's own **autorun.sh** pattern of launching all scheme configurations in the background simultaneously. We noticed that some of our runs were consistently being killed mid-simulation and, after inspecting the system logs, we confirmed this was a SIGKILL triggered by the OS's **out-of-memory** killer rather than a simulator crash. Our fix was to abandon parallel execution in favor of sequential reruns, using a small script to launch each configuration one at a time and wait for completion before starting the next.

**Topology configuration gap.** When we attempted to extend our topology-sensitivity experiments (Chapter 5) to a fat-tree (k=8) topology, we found that the repository's plotting scripts (`plot_fct.py`, `plot_queue.py`, `plot_uplink.py`) did not recognize `fat_k8_100G_OS2` in their internal `topo2bdp` lookup table, causing them to fail outright rather than degrade gracefully. We patched this lookup table ourselves to register the new topology's bandwidth-delay product, which let us proceed with fat-tree simulations.

Overall, we did not identify any correctness issues in the underlying `conweave-ns3` simulator's implementation of the load balancing schemes.

## 4.3. Reproduction

### Lossless RDMA, AliStorage2019, 50% Load

<center>
  <div style="display:inline-block; width:42%;">
    <img
      alt="Original paper figure 12a: Avg FCT Slowdown vs Flow Size at 50% load, comparing ECMP, DRILL, Conga, LetFlow, and ConWeave"
      src="figures/paper_lossless_50_avg_alistorage.png"
      style="width:100%"
      />
    <p>Original paper result (Fig. 12a) — Avg. FCT Slowdown vs. Flow Size at 50% average load.</p>
  </div>
  <div style="display:inline-block; width:42%; padding-left: 1em">
    <img
      alt="Our reproduction: Avg FCT Slowdown vs Flow Size at 50% load, comparing fecmp, Conga, LetFlow, and ConWeave on leaf_spine_128_100G_OS2 with lossless flow control"
      src="figures/AVG_TOPO_leaf_spine_128_100G_OS2_LOAD_50_FC_Lossless.png"
      style="width:100%"
      />
    <p>Our reproduction — Avg. FCT Slowdown vs. Flow Size, leaf-spine topology, lossless (PFC) flow control, 50% average load.</p>
  </div>
  <div style="display:inline-block; width:42%;">
    <img
      alt="Original paper figure 12b: p99 FCT Slowdown vs Flow Size at 50% load, comparing ECMP, DRILL, Conga, LetFlow, and ConWeave"
      src="figures/paper_lossless_50_p99_alistorage.png"
      style="width:100%"
      />
    <p>Original paper result (Fig. 12b) — p99 FCT Slowdown vs. Flow Size at 50% average load.</p>
  </div>
  <div style="display:inline-block; width:42%; padding-left: 1em">
    <img
      alt="Our reproduction: p99 FCT Slowdown vs Flow Size at 50% load, comparing fecmp, Conga, LetFlow, and ConWeave on leaf_spine_128_100G_OS2 with lossless flow control"
      src="figures/P99_TOPO_leaf_spine_128_100G_OS2_LOAD_50_FC_Lossless.png"
      style="width:100%"
      />
    <p>Our reproduction — p99 FCT Slowdown vs. Flow Size, leaf-spine topology, lossless (PFC) flow control, 50% average load.</p>
  </div>
</center>

The average FCT slowdown reproduction closely matches the original paper, with ConWeave clearly and consistently outperforming fecmp, conga, and letflow across nearly the entire flow-size range, only converging with the other schemes at the largest flow sizes (31K–2M) where all curves spike together. The p99 tail results show that ConWeave sits distinctly below conga throughout the range rather than converging with it, matching the qualitative separation reported in the paper, though we do notice conga's curve is noisier and sits a bit lower in our reproduction than in the original. Overall, we're satisfied that the core claim of the paper is valid: ConWeave delivering lower average and tail FCT slowdown than fecmp, Conga, and LetFlow, especially for large flows.

### Lossless RDMA, AliStorage2019, 80% Load

<center>
  <div style="display:inline-block; width:42%;">
    <img
      alt="Original paper figure 12c: Avg FCT Slowdown vs Flow Size at 80% load, comparing ECMP, DRILL, Conga, LetFlow, and ConWeave"
      src="figures/paper_lossless_80_avg_alistorage.png"
      style="width:100%"
      />
    <p>Original paper result (Fig. 12c) — Avg. FCT Slowdown vs. Flow Size at 80% average load.</p>
  </div>
  <div style="display:inline-block; width:42%; padding-left: 1em">
    <img
      alt="Our reproduction: Avg FCT Slowdown vs Flow Size at 80% load, comparing fecmp, Conga, LetFlow, and ConWeave on leaf_spine_128_100G_OS2 with lossless flow control"
      src="figures/AVG_TOPO_leaf_spine_128_100G_OS2_LOAD_80_CDF_AliStorage2019_FC_Lossless.png"
      style="width:100%"
      />
    <p>Our reproduction — Avg. FCT Slowdown vs. Flow Size, leaf-spine topology, lossless (PFC) flow control, 80% average load.</p>
  </div>
  <div style="display:inline-block; width:42%;">
    <img
      alt="Original paper figure 12d: p99 FCT Slowdown vs Flow Size at 80% load, comparing ECMP, DRILL, Conga, LetFlow, and ConWeave"
      src="figures/paper_lossless_80_p99_alistorage.png"
      style="width:100%"
      />
    <p>Original paper result (Fig. 12d) — p99 FCT Slowdown vs. Flow Size at 80% average load.</p>
  </div>
  <div style="display:inline-block; width:42%; padding-left: 1em">
    <img
      alt="Our reproduction: p99 FCT Slowdown vs Flow Size at 80% load, comparing fecmp, Conga, LetFlow, and ConWeave on leaf_spine_128_100G_OS2 with lossless flow control"
      src="figures/P99_TOPO_leaf_spine_128_100G_OS2_LOAD_80_CDF_AliStorage2019_FC_Lossless.png"
      style="width:100%"
      />
    <p>Our reproduction — p99 FCT Slowdown vs. Flow Size, leaf-spine topology, lossless (PFC) flow control, 80% average load.</p>
  </div>
</center>

At 80% load, we notice a clear shift in the story compared to the 50% load case: fecmp now climbs to be one of the worst performers alongside letflow, while conga now clearly separates out as the second-best scheme, a reordering that matches the original paper figure, where fecmp and letflow track together above conga for most of the range. We're glad to see ConWeave still holds its position as the clear winner in our reproduction, staying flat and low until the large-flow spike, consistent with ConWeave's dominance in the original at higher load. The p99 tail tells a similar story: we see fecmp and letflow essentially overlapping for most of the flow-size range, matching the tight fecmp/letflow pairing in the original, with conga sitting distinctly below them and ConWeave well below everything else until the tail spike. This ordering and separation between the four schemes reproduces the original's qualitative structure faithfully. Overall, we're satisfied that our reproduction captures the load-dependent behavior the paper describes: as load increases from 50% to 80%, ECMP-based schemes degrade substantially while ConWeave's advantage holds or even grows, and we don't see any major discrepancies in this pair of plots worth flagging as limitations.

### IRN RDMA, AliStorage2019, 50% Load

<center>
  <div style="display:inline-block; width:42%;">
    <img
      alt="Original paper figure (row 2a): Avg FCT Slowdown vs Flow Size at 50% load under IRN, comparing ECMP, DRILL, Conga, LetFlow, and ConWeave"
      src="figures/paper_irn_50_avg_alistorage.png"
      style="width:100%"
      />
    <p>Original paper result (Fig. 13a) — Avg. FCT Slowdown vs. Flow Size at 50% average load, IRN flow control.</p>
  </div>
  <div style="display:inline-block; width:42%; padding-left: 1em">
    <img
      alt="Our reproduction: Avg FCT Slowdown vs Flow Size at 50% load under IRN, comparing fecmp, Conga, LetFlow, and ConWeave on leaf_spine_128_100G_OS2"
      src="figures/AVG_TOPO_leaf_spine_128_100G_OS2_LOAD_50_FC_IRN.png"
      style="width:100%"
      />
    <p>Our reproduction — Avg. FCT Slowdown vs. Flow Size, leaf-spine topology, IRN flow control, 50% average load.</p>
  </div>
  <div style="display:inline-block; width:42%;">
    <img
      alt="Original paper figure (row 2b): p99 FCT Slowdown vs Flow Size at 50% load under IRN, comparing ECMP, DRILL, Conga, LetFlow, and ConWeave"
      src="figures/paper_irn_50_p99_alistorage.png"
      style="width:100%"
      />
    <p>Original paper result (Fig. 13b) — p99 FCT Slowdown vs. Flow Size at 50% average load, IRN flow control.</p>
  </div>
  <div style="display:inline-block; width:42%; padding-left: 1em">
    <img
      alt="Our reproduction: p99 FCT Slowdown vs Flow Size at 50% load under IRN, comparing fecmp, Conga, LetFlow, and ConWeave on leaf_spine_128_100G_OS2"
      src="figures/P99_TOPO_leaf_spine_128_100G_OS2_LOAD_50_FC_IRN.png"
      style="width:100%"
      />
    <p>Our reproduction — p99 FCT Slowdown vs. Flow Size, leaf-spine topology, IRN flow control, 50% average load.</p>
  </div>
</center>

Switching to IRN flow control at 50% load, we notice the gaps between schemes compress substantially compared to the lossless case, which is exactly what we'd expect, since IRN's retransmission-based loss recovery reduces the penalty for suboptimal load balancing decisions. In the average FCT plot, we see fecmp, conga, and letflow all clustering tightly together for most of the flow-size range, essentially indistinguishable from one another, while ConWeave still holds a small but consistent edge below them. This matches the original's tight clustering of fecmp/conga/letflow with ConWeave just barely underneath. We're glad this subtle separation survived the reproduction, since it would have been easy to lose in the noise given how close these curves sit. The p99 tail shows the same pattern reinforced: fecmp, conga, and letflow overlap almost perfectly across the whole range, while ConWeave clearly sits lower, and all schemes converge only at the very large-flow spike near 2M. However, while the original paper showed Conga tightly clustered and practically indistinguishable from the others, our reproduction clearly shows it into a visually distinguishable curve. Overall, we're satisfied that our reproduction captures the paper's point that IRN narrows the performance gap between load-balancing schemes relative to lossless PFC, while still preserving ConWeave's modest advantage, and we don't see meaningful discrepancies here worth flagging.

### IRN RDMA, AliStorage2019, 80% Load

<center>
  <div style="display:inline-block; width:42%;">
    <img
      alt="Original paper figure (row 2c): Avg FCT Slowdown vs Flow Size at 80% load under IRN, comparing ECMP, DRILL, Conga, LetFlow, and ConWeave"
      src="figures/paper_irn_80_avg_alistorage.png"
      style="width:100%"
      />
    <p>Original paper result (Fig. 13c) — Avg. FCT Slowdown vs. Flow Size at 80% average load, IRN flow control.</p>
  </div>
  <div style="display:inline-block; width:42%; padding-left: 1em">
    <img
      alt="Our reproduction: Avg FCT Slowdown vs Flow Size at 80% load under IRN, comparing fecmp, Conga, LetFlow, and ConWeave on leaf_spine_128_100G_OS2"
      src="figures/AVG_TOPO_leaf_spine_128_100G_OS2_LOAD_80_CDF_AliStorage2019_FC_IRN.png"
      style="width:100%"
      />
    <p>Our reproduction — Avg. FCT Slowdown vs. Flow Size, leaf-spine topology, IRN flow control, 80% average load.</p>
  </div>
  <div style="display:inline-block; width:42%;">
    <img
      alt="Original paper figure (row 2d): p99 FCT Slowdown vs Flow Size at 80% load under IRN, comparing ECMP, DRILL, Conga, LetFlow, and ConWeave"
      src="figures/paper_irn_80_p99_alistorage.png"
      style="width:100%"
      />
    <p>Original paper result (Fig. 13d) — p99 FCT Slowdown vs. Flow Size at 80% average load, IRN flow control.</p>
  </div>
  <div style="display:inline-block; width:42%; padding-left: 1em">
    <img
      alt="Our reproduction: p99 FCT Slowdown vs Flow Size at 80% load under IRN, comparing fecmp, Conga, LetFlow, and ConWeave on leaf_spine_128_100G_OS2"
      src="figures/P99_TOPO_leaf_spine_128_100G_OS2_LOAD_80_CDF_AliStorage2019_FC_IRN.png"
      style="width:100%"
      />
    <p>Our reproduction — p99 FCT Slowdown vs. Flow Size, leaf-spine topology, IRN flow control, 80% average load.</p>
  </div>
</center>

At 80% load with IRN flow control, we notice ConWeave is clearly the best performer in our reproduction, sitting well below fecmp, conga, and letflow across nearly the entire flow-size range in the average FCT plot, which matches the original's ordering where ConWeave similarly separates below the other three schemes. We're pleased to see conga consistently sitting as the second-best scheme in both plots, tracking below fecmp and letflow while staying above ConWeave, and fecmp/letflow largely overlapping each other in the upper band. The p99 tail shows the same story reinforced: ConWeave stays flat and low for almost the whole range before a sharp late rise near the tail, clearly separated from fecmp, letflow, and conga, which cluster together higher up. This matches the original's clean separation between ConWeave and the rest of the schemes, including the shape and timing of ConWeave's late spike. Overall, we're satisfied that this reproduction captures the paper's ranking and magnitudes well, with ConWeave's advantage holding under IRN at high load just as it does in the original.

### Lossless RDMA, Hadoop, 50% Load
 
<center>
  <div style="display:inline-block; width:42%;">
    <img
      alt="Original paper figure 23a: Avg FCT Slowdown vs Flow Size at 50% load, Hadoop traffic, lossless flow control"
      src="figures/paper_lossless_50_avg_hadoop.png"
      style="width:100%"
      />
    <p>Original paper result (Fig. 23a) — Avg. FCT Slowdown vs. Flow Size at 50% average load, Hadoop traffic, lossless (PFC) flow control.</p>
  </div>
  <div style="display:inline-block; width:42%; padding-left: 1em">
    <img
      alt="Our reproduction: Avg FCT Slowdown vs Flow Size at 50% load, Hadoop traffic, lossless flow control"
      src="figures/AVG_TOPO_leaf_spine_128_100G_OS2_LOAD_50_CDF_FbHdp2015_FC_Lossless.png"
      style="width:100%"
      />
    <p>Our reproduction — Avg. FCT Slowdown vs. Flow Size, leaf-spine topology, Hadoop traffic, lossless (PFC) flow control, 50% average load.</p>
  </div>
  <div style="display:inline-block; width:42%;">
    <img
      alt="Original paper figure 23b: p99 FCT Slowdown vs Flow Size at 50% load, Hadoop traffic, lossless flow control"
      src="figures/paper_lossless_50_p99_hadoop.png"
      style="width:100%"
      />
    <p>Original paper result (Fig. 23b) — p99 FCT Slowdown vs. Flow Size at 50% average load, Hadoop traffic, lossless (PFC) flow control.</p>
  </div>
  <div style="display:inline-block; width:42%; padding-left: 1em">
    <img
      alt="Our reproduction: p99 FCT Slowdown vs Flow Size at 50% load, Hadoop traffic, lossless flow control"
      src="figures/P99_TOPO_leaf_spine_128_100G_OS2_LOAD_50_CDF_FbHdp2015_FC_Lossless.png"
      style="width:100%"
      />
    <p>Our reproduction — p99 FCT Slowdown vs. Flow Size, leaf-spine topology, Hadoop traffic, lossless (PFC) flow control, 50% average load.</p>
  </div>
</center>

Switching to the Hadoop workload at 50% load with lossless flow control, we're pleased to see the reproduction holds up well, with the same qualitative pattern we've come to expect from ConWeave. In the average FCT plot, fecmp, conga, and letflow all cluster tightly together for most of the flow-size range, with ConWeave sitting just barely below them, a consistent separation that matches the original closely, including the shape of the mid-range jump before all schemes converge sharply near the tail. We notice the p99 tail tells a similarly faithful story: fecmp, letflow, and conga overlap for most of the range while ConWeave tracks consistently lower, and all curves show the same characteristic dip in the mid-range before spiking together at the largest flow sizes. This matches the original's structure well, down to the magnitude of ConWeave's advantage over the other three schemes. Overall, we're satisfied that the Hadoop workload reproduction at 50% load with lossless flow control preserves both the relative ordering and the general shape of the curves from the original paper, with no discrepancies significant enough to flag as limitations. 

### IRN RDMA, Hadoop, 50% Load
 
<center>
  <div style="display:inline-block; width:42%;">
    <img
      alt="Original paper figure 24a: Avg FCT Slowdown vs Flow Size at 50% load, Hadoop traffic, IRN flow control"
      src="figures/paper_irn_50_avg_hadoop.png"
      style="width:100%"
      />
    <p>Original paper result (Fig. 24a) — Avg. FCT Slowdown vs. Flow Size at 50% average load, Hadoop traffic, IRN flow control.</p>
  </div>
  <div style="display:inline-block; width:42%; padding-left: 1em">
    <img
      alt="Our reproduction: Avg FCT Slowdown vs Flow Size at 50% load, Hadoop traffic, IRN flow control"
      src="figures/AVG_TOPO_leaf_spine_128_100G_OS2_LOAD_50_CDF_FbHdp2015_FC_IRN.png"
      style="width:100%"
      />
    <p>Our reproduction — Avg. FCT Slowdown vs. Flow Size, leaf-spine topology, Hadoop traffic, IRN flow control, 50% average load.</p>
  </div>
  <div style="display:inline-block; width:42%;">
    <img
      alt="Original paper figure 24b: p99 FCT Slowdown vs Flow Size at 50% load, Hadoop traffic, IRN flow control"
      src="figures/paper_irn_50_p99_hadoop.png"
      style="width:100%"
      />
    <p>Original paper result (Fig. 24b) — p99 FCT Slowdown vs. Flow Size at 50% average load, Hadoop traffic, IRN flow control.</p>
  </div>
  <div style="display:inline-block; width:42%; padding-left: 1em">
    <img
      alt="Our reproduction: p99 FCT Slowdown vs Flow Size at 50% load, Hadoop traffic, IRN flow control"
      src="figures/P99_TOPO_leaf_spine_128_100G_OS2_LOAD_50_CDF_FbHdp2015_FC_IRN.png"
      style="width:100%"
      />
    <p>Our reproduction — p99 FCT Slowdown vs. Flow Size, leaf-spine topology, Hadoop traffic, IRN flow control, 50% average load.</p>
  </div>
</center>

With Hadoop traffic under IRN flow control at 50% load, we notice the gaps between schemes compress even further than in other IRN scenarios, and our reproduction captures this closely. In the average FCT plot, fecmp, conga, and letflow overlap almost completely for most of the flow-size range, with ConWeave tracking just slightly below or within the same band, and all four schemes rise together sharply only near the tail. This tight clustering with minimal separation matches the original well, where fecmp, conga, and letflow are similarly indistinguishable from each other for most of the range. We're glad to see the p99 tail preserves a small but visible ConWeave advantage: fecmp, letflow, and conga cluster together while ConWeave sits consistently a bit lower, before all schemes spike together at the tail. This mirrors the original's structure, where ConWeave maintains a modest edge under the fecmp/conga/letflow cluster throughout the mid range flow sizes. Overall, we're satisfied that this reproduction confirms the paper's point that IRN substantially narrows the performance differences between load balancing schemes under Hadoop traffic, while ConWeave still retains a small, consistent advantage, and we don't see any discrepancies here worth flagging as limitations.

### Cumulative Distribution Function (CDF) of the throughput imbalance across ToR uplinks for the AliCloud Storage workload under IRN RDMA

<center>
  <div style="display:inline-block; width:42%;">
    <img
      alt="Original paper figure 14a: Load imbalance between throughput of ToR uplinks for 50% Avg.Load in IRN RDMA."
      src="figures/paper_14a_figure.png"
      style="width:100%"
      />
    <p>Original paper result (Fig. 14a) — Load imbalance between throughput of ToR uplinks for 50% Avg.Load in IRN RDMA.</p>
  </div>
  <div style="display:inline-block; width:42%; padding-left: 1em">
    <img
      alt="Our reproduction: Load imbalance between throughput of ToR uplinks for 50% Avg.Load in IRN RDMA"
      src="figures/reproduction_14a_figure.png"
      style="width:100%"
      />
    <p>Our reproduction — Load imbalance between throughput of ToR uplinks for 50% Avg.Load in IRN RDMA.</p>
  </div>
  <div style="display:inline-block; width:42%;">
    <img
      alt="Original paper figure 14b: Load imbalance between throughput of ToR uplinks for 80% Avg.Load in IRN RDMA"
      src="figures/paper_14b_figure.png"
      style="width:100%"
      />
    <p>Original paper result (Fig. 14b) — Load imbalance between throughput of ToR uplinks for 80% Avg.Load in IRN RDMA.</p>
  </div>
  <div style="display:inline-block; width:42%; padding-left: 1em">
    <img
      alt="Our reproduction: Load imbalance between throughput of ToR uplinks for 80% Avg.Load in IRN RDMA"
      src="figures/reproduction_14b_figure.png"
      style="width:100%"
      />
    <p>Our reproduction — Load imbalance between throughput of ToR uplinks for 80% Avg.Load in IRN RDMA.</p>
  </div>
</center>

At 50% load, we notice ConWeave's CDF sits distinctly to the left of and rises well above fecmp, conga, and letflow across most of the imbalance range, reaching CDF 0.8 by around 150% imbalance, while the other three schemes only reach 0.4-0.5 at that same point, which confirms ConWeave achieves meaningfully more balanced throughput across ToR uplinks, and this matches the original's qualitative separation between ConWeave and the fecmp/conga/letflow cluster reasonably well. We highlight that fecmp, conga, and letflow are essentially indistinguishable from one another in both the original and our reproduction, forming a single tight cluster shifted well to the right of ConWeave, consistent with the paper's claim that these schemes struggle to find sufficient flowlet boundaries in RDMA traffic and therefore fail to achieve good load spreading. At 80% load, we're pleased to see this separation preserved and if anything slightly sharper: ConWeave's CDF again sits clearly left of the fecmp/conga/letflow cluster, reaching CDF 0.8 around 60-70% imbalance versus 90-100% for the other schemes, mirroring the original's pattern where ConWeave's curve pulls left of the pack at higher load as well. Overall, we're satisfied this reproduction supports the claim that ConWeave's continuous RTT-based rerouting achieves substantially better load distribution across ToR uplinks than fecmp, conga, and letflow, and this improvement in the underlying load-balancing mechanism is consistent with the FCT slowdown improvements we've observed throughout the rest of our reproduction.

### Total queue memory overhead per switch

<center>
  <div style="display:inline-block; width:42%;">
    <img
      alt="Original paper figure 16a: Total queue memory overhead per switch for 50% Avg.Load"
      src="figures/paper_16a_figure.png"
      style="width:100%"
      />
    <p>Original paper result (Fig. 16a) — Total queue memory overhead per switch for 50% Avg.Load.</p>
  </div>
  <div style="display:inline-block; width:42%; padding-left: 1em">
    <img
      alt="Our reproduction: Total queue memory overhead per switch for 50% Avg.Load"
      src="figures/reproduction_16a_figure.png"
      style="width:100%"
      />
    <p>Our reproduction — Total queue memory overhead per switch for 50% Avg.Load.</p>
  </div>
  <div style="display:inline-block; width:42%;">
    <img
      alt="Original paper figure 16b: Total queue memory overhead per switch for 80% Avg.Load"
      src="figures/paper_16b_figure.png"
      style="width:100%"
      />
    <p>Original paper result (Fig. 16b) — Total queue memory overhead per switch for 80% Avg.Load.</p>
  </div>
  <div style="display:inline-block; width:42%; padding-left: 1em">
    <img
      alt="Our reproduction: Total queue memory overhead per switch for 80% Avg.Load"
      src="figures/reproduction_16b_figure.png"
      style="width:100%"
      />
    <p>Our reproduction — Total queue memory overhead per switch for 80% Avg.Load.</p>
  </div>
</center>

At 50% load, we notice both Lossless RDMA and IRN RDMA curves in our reproduction rise steeply and reach CDF 1.0 well under 1MB of total reorder queue size, with IRN RDMA consistently sitting to the left of Lossless RDMA, meaning IRN requires less reordering-buffer memory than Lossless, which matches the ordering in the original Figure 16a exactly. We're glad to see the absolute values line up closely too: our reproduction's Lossless curve reaches CDF 1.0 around 0.8MB, very close to the original's 0.75-1MB range, and both curves show the same steep initial rise (already at CDF 0.4-0.5 by a small fraction of a megabyte) before flattening out. We highlight that the 80% load case (Figure 16b vs. our reproduction) is where the results are most reassuring from a feasibility standpoint: even under higher load, our reproduction shows both curves still saturating well under 4MB total reorder queue size, with IRN RDMA again clearly to the left of Lossless RDMA. The shapes match the original closely: IRN rising sharply and completing near 1MB, while Lossless takes longer to reach CDF 1.0, extending out toward 3-3.5MB, consistent with the original's Lossless curve extending to nearly 3MB. Overall, we're satisfied that our reproduction confirms the paper's core feasibility claim: even at high network load, ConWeave's required reorder-queue memory per switch remains in the single-digit-megabyte range, which corresponds to only a fraction of available buffer space on commodity switching ASICs which typically have tens of MBs.


# 5. Further Exploration

Chapter 4 validated ConWeave's central claim on the exact configurations the paper reports: a fixed leaf-spine topology, two cloud workloads (AliStorage2019 and FbHadoop2015), and conventional RDMA flow control patterns. That validation leaves open a broader question the paper itself does not directly address: **how much of ConWeave's advantage is specific to the conditions it was evaluated under?**

We investigate this along **three axes**, **changing one variable at a time** relative to Chapter 4 baseline while holding the rest fixed:

- **Topology (Section 5.1).** The paper evaluates ConWeave exclusively on leaf-spine. We run the same and additional workloads and load balancing schemes on a deeper, higher path diversity Fat-tree (k=8) fabric.
- **Workload (Section 5.2).** We hold the topology fixed and instead vary the traffic pattern, to isolate how much of ConWeave's advantage depends on the specific flow-size distributions.
- **Traffic class (Section 5.3).** Both the paper and Chapter 4 evaluate ConWeave exclusively on traditional, independent flows. Modern AI training workloads, instead, generate structured collective communication patterns (e.g., all-to-all), with synchronized, large, and highly regular flows very different from the traffic ConWeave was designed around.

**Context**

To properly interpret the results, here is a brief recap of the Cumulative Distribution Functions (CDFs) used to generate the traffic for each workload:

| Workload | Profile |
|---|---|
| AliStorage2019 | 69% mice flows (4–8KB), elephant flows up to 2MB |
| FbHdp2015 | > 60% flows <1KB, with heavy-tailed data blocks up to 10MB |
| Mining | 80% flows <10KB, 20% elephant flows up to 1GB |
| Search | Hard floor at 9KB (15% of flows sit exactly there), smooth heavy tail up to 30MB |


## 5.1. Topology Sensitivity (workload held fixed, netload 50)

In this section, we shift our focus from load-balancing scheme comparison to **topology sensitivity**, keeping the workload fixed while varying the underlying network topology between our **leaf-spine baseline** and a **fat-tree (k=8)** configuration. Since fat-tree's deeper multi-tier structure offers **more equal-cost paths and longer routes** than the flatter leaf-spine design, we would like to highlight that this is a meaningful experiment for the following reason. If ConWeave's benefits persist across topologies, that strengthens the paper's generalizability claim, whereas if we notice the gaps between schemes narrowing or widening significantly on fat-tree, this would suggest that topology-specific characteristics play a larger role in load-balancing effectiveness than the original evaluation alone reveals.

### 5.1.1. Alistorage Workload

### Lossless RDMA - Alistorage

<center>
  <div style="display:inline-block; width:42%;">
    <img
      alt="Leaf-spine reproduction: Avg FCT Slowdown vs Flow Size at 50% load, AliStorage traffic, lossless flow control"
      src="figures/AVG_TOPO_leaf_spine_128_100G_OS2_LOAD_50_FC_Lossless.png"
      style="width:100%"
      />
    <p>Avg. FCT Slowdown vs. Flow Size, leaf-spine topology, lossless (PFC) flow control, 50% average load.</p>
  </div>
  <div style="display:inline-block; width:42%; padding-left: 1em">
    <img
      alt="Fat-tree k=8 reproduction: Avg FCT Slowdown vs Flow Size at 50% load, AliStorage traffic, lossless flow control"
      src="figures/AVG_TOPO_fat_k8_100G_OS2_LOAD_50_CDF_AliStorage2019_FC_Lossless.png"
      style="width:100%"
      />
    <p>Avg. FCT Slowdown vs. Flow Size, fat-k8 topology, lossless (PFC) flow control, 50% average load.</p>
  </div>
  <div style="display:inline-block; width:42%;">
    <img
      alt="Leaf-spine reproduction: p99 FCT Slowdown vs Flow Size at 50% load, AliStorage traffic, lossless flow control"
      src="figures/P99_TOPO_leaf_spine_128_100G_OS2_LOAD_50_FC_Lossless.png"
      style="width:100%"
      />
    <p>p99 FCT Slowdown vs. Flow Size, leaf-spine topology, lossless (PFC) flow control, 50% average load.</p>
  </div>
  <div style="display:inline-block; width:42%; padding-left: 1em">
    <img
      alt="Fat-tree k=8 reproduction: p99 FCT Slowdown vs Flow Size at 50% load, AliStorage traffic, lossless flow control"
      src="figures/P99_TOPO_fat_k8_100G_OS2_LOAD_50_CDF_AliStorage2019_FC_Lossless.png"
      style="width:100%"
      />
    <p>p99 FCT Slowdown vs. Flow Size, fat-k8 topology, lossless (PFC) flow control, 50% average load.</p>
  </div>
</center>

Comparing the leaf-spine and fat-tree topologies under the same AliStorage2019 workload at 50% load under lossless flow control, we notice the **overall magnitude of FCT slowdown increases** across all schemes **on fat-tree relative to leaf-spine**, which makes sense given the deeper multi-tier structure introduces more hops and more opportunities for **hash collisions or path imbalance**. In the **average FCT plot**, fecmp, conga, and letflow cluster together around 2.5-3 on fat-tree compared to 1.8-2 on leaf-spine, while ConWeave maintains its relative advantage in both topologies, sitting distinctly below the cluster. **The ordering is preserved** even though the **absolute values shift upward** on the deeper topology. We highlight that this pattern holds even more clearly in the **p99 tail**: on fat-tree, fecmp/conga/letflow rise to 14-15 while ConWeave stays remarkably flat around 5, a gap that's proportionally similar to the separation we see on leaf-spine. Overall, we're encouraged that **ConWeave's relative advantage** over other schemes **generalizes well** from leaf-spine to fat-tree, supporting the idea that **its congestion-aware rerouting benefits aren't an artifact of the specific topology** used in the original paper's evaluation.

### IRN RDMA - Alistorage

<center>
  <div style="display:inline-block; width:42%;">
    <img
      alt="Leaf-spine reproduction: Avg FCT Slowdown vs Flow Size at 50% load, AliStorage traffic, IRN flow control"
      src="figures/AVG_TOPO_leaf_spine_128_100G_OS2_LOAD_50_FC_IRN.png"
      style="width:100%"
      />
    <p>Avg. FCT Slowdown vs. Flow Size, leaf-spine topology, IRN flow control, 50% average load.</p>
  </div>
  <div style="display:inline-block; width:42%; padding-left: 1em">
    <img
      alt="Fat-tree k=8 reproduction: Avg FCT Slowdown vs Flow Size at 50% load, AliStorage traffic, IRN flow control"
      src="figures/AVG_TOPO_fat_k8_100G_OS2_LOAD_50_FC_IRN.png"
      style="width:100%"
      />
    <p>Avg. FCT Slowdown vs. Flow Size, fat-k8 topology, IRN flow control, 50% average load.</p>
  </div>
  <div style="display:inline-block; width:42%;">
    <img
      alt="Leaf-spine reproduction: p99 FCT Slowdown vs Flow Size at 50% load, AliStorage traffic, IRN flow control"
      src="figures/P99_TOPO_leaf_spine_128_100G_OS2_LOAD_50_FC_IRN.png"
      style="width:100%"
      />
    <p>p99 FCT Slowdown vs. Flow Size, leaf-spine topology, IRN flow control, 50% average load.</p>
  </div>
  <div style="display:inline-block; width:42%; padding-left: 1em">
    <img
      alt="Fat-tree k=8 reproduction: p99 FCT Slowdown vs Flow Size at 50% load, AliStorage traffic, IRN flow control"
      src="figures/P99_TOPO_fat_k8_100G_OS2_LOAD_50_FC_IRN.png"
      style="width:100%"
      />
    <p>p99 FCT Slowdown vs. Flow Size, fat-k8-100G topology, IRN flow control, 50% average load.</p>
  </div>
</center>

With IRN flow control on the AliStorage2019 workload at 50% load, we notice that fat-tree again **pushes the absolute values of FCT slowdown higher than leaf-spine**, but the effect is much more compressed than under lossless PFC, consistent with IRN's general tendency to narrow performance gaps across topologies. In the **average FCT plot**, fecmp, conga, and letflow overlap tightly around 1.7-1.8 on fat-tree compared to 1.3-1.5 on leaf-spine, while ConWeave still tracks visibly below the cluster in both cases. The relative separation is fairly similar across topologies here, unlike the lossless case where the gap widened noticeably on fat-tree. We highlight, however, that the **p99 tail** shows a much sharper topology effect: on fat-tree the fecmp/letflow/conga cluster jumps to 6-7 compared to 4-5 on leaf-spine, while ConWeave's curve stays almost identical in absolute terms across both topologies. Overall, we're encouraged that ConWeave's tail-latency benefit appears to strengthen rather than weaken as topology depth increases under IRN.


### 5.1.2 Hadoop Workload

### Lossless RDMA - Hadoop

<center>
  <div style="display:inline-block; width:42%;">
    <img
      alt="Leaf-spine reproduction: Avg FCT Slowdown vs Flow Size at 50% load, Hadoop traffic, lossless flow control"
      src="figures/AVG_TOPO_leaf_spine_128_100G_OS2_LOAD_50_CDF_FbHdp2015_FC_Lossless.png"
      style="width:100%"
      />
    <p>Avg. FCT Slowdown vs. Flow Size, leaf-spine topology, Hadoop traffic, lossless (PFC) flow control, 50% average load.</p>
  </div>
  <div style="display:inline-block; width:42%; padding-left: 1em">
    <img
      alt="Fat-tree k=8 reproduction: Avg FCT Slowdown vs Flow Size at 50% load, Hadoop traffic, lossless flow control"
      src="figures/AVG_TOPO_fat_k8_100G_OS2_LOAD_50_CDF_FbHdp2015_FC_Lossless.png"
      style="width:100%"
      />
    <p>Avg. FCT Slowdown vs. Flow Size, fat-k8 topology, Hadoop traffic, lossless (PFC) flow control, 50% average load.</p>
  </div>
  <div style="display:inline-block; width:42%;">
    <img
      alt="Leaf-spine reproduction: p99 FCT Slowdown vs Flow Size at 50% load, Hadoop traffic, lossless flow control"
      src="figures/P99_TOPO_leaf_spine_128_100G_OS2_LOAD_50_CDF_FbHdp2015_FC_Lossless.png"
      style="width:100%"
      />
    <p>p99 FCT Slowdown vs. Flow Size, leaf-spine topology, Hadoop traffic, lossless (PFC) flow control, 50% average load.</p>
  </div>
  <div style="display:inline-block; width:42%; padding-left: 1em">
    <img
      alt="Fat-tree k=8 reproduction: p99 FCT Slowdown vs Flow Size at 50% load, Hadoop traffic, lossless flow control"
      src="figures/P99_TOPO_fat_k8_100G_OS2_LOAD_50_CDF_FbHdp2015_FC_Lossless.png"
      style="width:100%"
      />
    <p>p99 FCT Slowdown vs. Flow Size, fat-k8 topology, Hadoop traffic, lossless (PFC) flow control, 50% average load.</p>
  </div>
</center>

With the Hadoop workload under lossless flow control at 50% load, we notice the topology sensitivity pattern here mirrors what we observed with AliStorage traffic: **the overall magnitude of FCT slowdown scales up** noticeably **on fat-tree relative to leaf-spine**, even though **the qualitative ordering between schemes is preserved**. In the **average FCT plot**, fecmp, letflow, and conga cluster together and stay flat around 1.7-1.8 on fat-tree for most of the flow-size range compared to 1.4-1.5 on leaf-spine, while ConWeave maintains a consistent edge below the cluster on both topologies (1.5 on fat-tree vs 1.3 on leaf-spine), with all schemes converging into a shared spike at the tail, reaching 9-10 on fat-tree vs 3.5-4 on leaf-spine, a substantially larger jump than we've seen elsewhere. We highlight that the **p99 tail** shows this amplification even more: on leaf-spine the tail spike tops out around 20-25, while on fat-tree it climbs to 50-60, more than double the leaf-spine peak, even though the mid-range behavior stays proportionally consistent between the two topologies. Overall, we're struck that **Hadoop's tail-flow behavior is considerably more sensitive to topology depth than AliStorage's was**, suggesting that the combination of Hadoop's flow-size distribution and fat-tree's additional hops compounds tail latency more severely.

### IRN RDMA - Hadoop

<center>
  <div style="display:inline-block; width:42%;">
    <img
      alt="Leaf-spine reproduction: Avg FCT Slowdown vs Flow Size at 50% load, Hadoop traffic, IRN flow control"
      src="figures/AVG_TOPO_leaf_spine_128_100G_OS2_LOAD_50_CDF_FbHdp2015_FC_IRN.png"
      style="width:100%"
      />
    <p>Avg. FCT Slowdown vs. Flow Size, leaf-spine topology, Hadoop traffic, IRN flow control, 50% average load.</p>
  </div>
  <div style="display:inline-block; width:42%; padding-left: 1em">
    <img
      alt="Fat-tree k=8 reproduction: Avg FCT Slowdown vs Flow Size at 50% load, Hadoop traffic, IRN flow control"
      src="figures/AVG_TOPO_fat_k8_100G_OS2_LOAD_50_CDF_FbHdp2015_FC_IRN.png"
      style="width:100%"
      />
    <p>Avg. FCT Slowdown vs. Flow Size, fat-k8 topology, Hadoop traffic, IRN flow control, 50% average load.</p>
  </div>
  <div style="display:inline-block; width:42%;">
    <img
      alt="Leaf-spine reproduction: p99 FCT Slowdown vs Flow Size at 50% load, Hadoop traffic, IRN flow control"
      src="figures/P99_TOPO_leaf_spine_128_100G_OS2_LOAD_50_CDF_FbHdp2015_FC_IRN.png"
      style="width:100%"
      />
    <p>p99 FCT Slowdown vs. Flow Size, leaf-spine topology, Hadoop traffic, IRN flow control, 50% average load.</p>
  </div>
  <div style="display:inline-block; width:42%; padding-left: 1em">
    <img
      alt="Fat-tree k=8 reproduction: p99 FCT Slowdown vs Flow Size at 50% load, Hadoop traffic, IRN flow control"
      src="figures/P99_TOPO_fat_k8_100G_OS2_LOAD_50_CDF_FbHdp2015_FC_IRN.png"
      style="width:100%"
      />
    <p>p99 FCT Slowdown vs. Flow Size, fat-k8 topology, Hadoop traffic, IRN flow control, 50% average load.</p>
  </div>
</center>

With the Hadoop workload under IRN flow control at 50% load, we notice the same amplified topology sensitivity pattern that we highlighted under lossless flow control, indicating that IRN does not meaningfully soften this particular effect the way it did for AliStorage traffic. In the **average FCT plot**, fecmp, letflow, and conga stay tightly clustered around 1.3-1.4 on leaf-spine compared to 1.5 on fat-tree for most of the flow-size range, with ConWeave tracking just below the cluster on both topologies, but the tail spike again diverges sharply between topologies, reaching 4 on leaf-spine vs 8-9 on fat-tree, more than double, essentially mirroring the magnitude gap we saw under lossless flow control rather than narrowing it. We highlight that the **p99 tail** shows this same amplification even more clearly: the leaf-spine tail spike tops out around 15-16 while fat-tree's climbs to 30-35, again roughly double, and interestingly ConWeave's separation from the other schemes actually appears to widen at the tail on fat-tree (dropping to 13 while fecmp/letflow/conga surge to 30+) compared to leaf-spine, where all four schemes converge more tightly at the spike. Overall, we're surprised that IRN, which substantially compressed topology-driven differences for AliStorage traffic, does very little here, reinforcing our sense that **Hadoop's flow-size distribution** combined with **fat-tree's added depth** produces a distinctly **severe tail-latency effect** that **flow control mode alone cannot mitigate**, though ConWeave's relative tail advantage over the other schemes appears to hold or even strengthen under these conditions.

### 5.1.3 Mining Workload

### Lossless RDMA - Mining

<center>
  <div style="display:inline-block; width:42%;">
    <img
      alt="Leaf-spine reproduction: Avg FCT Slowdown vs Flow Size at 50% load, Mining traffic, lossless flow control"
      src="figures/AVG_TOPO_leaf_spine_128_100G_OS2_LOAD_50_CDF_mining_FC_Lossless.png"
      style="width:100%"
      />
    <p>Avg. FCT Slowdown vs. Flow Size, leaf-spine topology, Mining traffic, lossless (PFC) flow control, 50% average load.</p>
  </div>
  <div style="display:inline-block; width:42%; padding-left: 1em">
    <img
      alt="Fat-tree k=8 reproduction: Avg FCT Slowdown vs Flow Size at 50% load, Mining traffic, lossless flow control"
      src="figures/AVG_TOPO_fat_k8_100G_OS2_LOAD_50_mining_FC_Lossless.png"
      style="width:100%"
      />
    <p>Avg. FCT Slowdown vs. Flow Size, fat-k8 topology, Mining traffic, lossless (PFC) flow control, 50% average load.</p>
  </div>
  <div style="display:inline-block; width:42%;">
    <img
      alt="Leaf-spine reproduction: p99 FCT Slowdown vs Flow Size at 50% load, Mining traffic, lossless flow control"
      src="figures/P99_TOPO_leaf_spine_128_100G_OS2_LOAD_50_CDF_mining_FC_Lossless.png"
      style="width:100%"
      />
    <p>p99 FCT Slowdown vs. Flow Size, leaf-spine topology, Mining traffic, lossless (PFC) flow control, 50% average load.</p>
  </div>
  <div style="display:inline-block; width:42%; padding-left: 1em">
    <img
      alt="Fat-tree k=8 reproduction: p99 FCT Slowdown vs Flow Size at 50% load, Mining traffic, lossless flow control"
      src="figures/P99_TOPO_fat_k8_100G_OS2_LOAD_50_mining_FC_Lossless.png"
      style="width:100%"
      />
    <p>p99 FCT Slowdown vs. Flow Size, fat-k8 topology, Mining traffic, lossless (PFC) flow control, 50% average load.</p>
  </div>
</center>

With the Mining workload under lossless flow control at 50% load, we notice the **topology sensitivity effect is far more dramatic** here than with the traffic patterns we've examined so far, and the scale of the flow sizes involved highlights that Mining traffic includes substantially larger flows than AliStorage or Hadoop. In the **average FCT plot**, both topologies show all four schemes staying essentially flat and overlapping around 1 for the vast majority of flow sizes, with the real divergence only appearing at the extreme tail: on leaf-spine the peak reaches 3, while on fat-tree it climbs noticeably higher to 3.5-3.7. We notice ConWeave separates more clearly from the pack on fat-tree in this tail region than it does on leaf-spine. We highlight that the **p99 tail** tells a more interesting story: on leaf-spine, all four schemes are fairly noisy and tightly interleaved throughout the mid-range, whereas on fat-tree the schemes stay flatter and closer together at lower values (2) for most of the range before letflow spikes out distinctly above the rest (10) right before the final drop-off. Overall, we're intrigued that Mining traffic itself concentrates its **properties in a narrow band of very large flows** rather than **distributing them across the range**, and it's specifically at those **extremes** that topology choice **makes its biggest difference**, a distinct pattern worth highlighting relative to our AliStorage and Hadoop results, where topology sensitivity was more evenly **spread across the flow-size spectrum**.

### IRN RDMA - Mining

<center>
  <div style="display:inline-block; width:42%;">
    <img
      alt="Leaf-spine reproduction: Avg FCT Slowdown vs Flow Size at 50% load, Mining traffic, IRN flow control"
      src="figures/AVG_TOPO_leaf_spine_128_100G_OS2_LOAD_50_CDF_mining_FC_IRN.png"
      style="width:100%"
      />
    <p>Avg. FCT Slowdown vs. Flow Size, leaf-spine topology, Mining traffic, IRN flow control, 50% average load.</p>
  </div>
  <div style="display:inline-block; width:42%; padding-left: 1em">
    <img
      alt="Fat-tree k=8 reproduction: Avg FCT Slowdown vs Flow Size at 50% load, Mining traffic, IRN flow control"
      src="figures/AVG_TOPO_fat_k8_100G_OS2_LOAD_50_mining_FC_IRN.png"
      style="width:100%"
      />
    <p>Avg. FCT Slowdown vs. Flow Size, fat-k8 topology, Mining traffic, IRN flow control, 50% average load.</p>
  </div>
  <div style="display:inline-block; width:42%;">
    <img
      alt="Leaf-spine reproduction: p99 FCT Slowdown vs Flow Size at 50% load, Mining traffic, IRN flow control"
      src="figures/P99_TOPO_leaf_spine_128_100G_OS2_LOAD_50_CDF_mining_FC_IRN.png"
      style="width:100%"
      />
    <p>p99 FCT Slowdown vs. Flow Size, leaf-spine topology, Mining traffic, IRN flow control, 50% average load.</p>
  </div>
  <div style="display:inline-block; width:42%; padding-left: 1em">
    <img
      alt="Fat-tree k=8 reproduction: p99 FCT Slowdown vs Flow Size at 50% load, Mining traffic, IRN flow control"
      src="figures/P99_TOPO_fat_k8_100G_OS2_LOAD_50_mining_FC_IRN.png"
      style="width:100%"
      />
    <p>p99 FCT Slowdown vs. Flow Size, fat-k8 topology, Mining traffic, IRN flow control, 50% average load.</p>
  </div>
</center>

With the Mining workload under IRN flow control at 50% load, we notice the same **tail-concentrated pattern** as before, and the results here look remarkably close to that lossless case, suggesting **IRN's benefit is muted** for Mining traffic much as it was for Hadoop. In the **average FCT plot**, all schemes again stay flat around 1 for the majority of the flow-size range on both topologies, with divergence only emerging at the extreme tail: leaf-spine peaks around 2.3-2.5 while fat-tree climbs substantially higher to 3.5-3.7, and we highlight that Conweave maintains a visible separation from fecmp/letflow/conga at the tail on both topologies, more pronounced on fat-tree where the gap between conweave (2.5) and the rest (3.5) is widest. The **p99 tail** shows a similar structure to what we noted under lossless: on leaf-spine, the four schemes are noisy but tightly bunched throughout the mid-range before converging into a shared spike (13-14) near the tail with only modest separation between schemes, whereas on fat-tree the schemes stay lower and flatter (2) for most of the range before fecmp, letflow, and conga spike out well above conweave (12 vs 8) right at the tail. Overall, we're struck that **IRN doesn't meaningfully compress the topology-driven gaps** for Mining traffic any more than it did under lossless flow control, reinforcing our earlier observation that Mining's extreme-tail-dominated behavior makes topology depth the primary driver of performance differences here.

## 5.2 Workload Sensitivity (topology held fixed, netload 50)

In this section, we shift our focus again: rather than comparing topologies, we **only vary the traffic pattern**. By holding the topology and the network load constant (50%), we aim to evaluate how much of ConWeave’s performance advantage is specific to the standard workloads it was initially evaluated under and how effectively it adapts to vastly different traffic distributions.
Because each workload's CDF spans a different flow-size range, the flow-size curves used in Section 4 **can't be overlaid across workloads**, for this reason, a shared x-axis requires collapsing each run in one representative number first. For this comparison, we chose to summarize each simulation run with the **99th-percentile FCT slowdown**, computed separately for **short (<=100KB) and long (>100KB) flows**. We chose the p99 tail metric rather than the average because average FCTs are dominated by the majority of well-behaved flows and can easily mask a scenario where a load balancer severely penalizes a small fraction of traffic, which is exactly the failure mode a load balancer is meant to prevent. Furthermore, we compute this statistic for **flows ≤100KB** because they are the **most exposed** ones to a **single bad routing decision**, in fact a short flow completes within a single or very few RTTs, so its outcome is dominated by the routing choice made at flow start, leaving no time to detect congestion and recover. Therefore, the short-flow slowdown measures the **accuracy of a scheme's initial routing decisions**. We compute the same statistic separately for **long flows (>100KB)** because they **persist across many RTTs**; this extended duration provides load balancers with repeated **opportunities to detect emerging congestion and reroute the traffic mid-flight**. Consequently, the long-flow slowdown serves as a measure of a scheme's dynamic recovery capability rather than just the cost of its first decision.

### 5.2.1 Leaf-spine fixed

### Short flows

<center>
  <div style="display:inline-block; width:100%;">
    <img
      alt=""
      src="figures/BarChart_Dynamic_Load50_leaf_short.png"
      style="width:100%"
      />
    <p> p99 FCT slowdown, short messages (<=100KB), leaf spine topology, 50% load.</p>
  </div>
</center>


| Workload | Lossless ECMP | Lossless ConWeave | Ratio (ECMP/ConWeave) | IRN ECMP | IRN ConWeave | Ratio (ECMP/ConWeave)
|---|---|---|---|---|---|---|
| AliStorage2019 | 8.71 | 4.01 | 2.17 | 4.60 | 2.97 | 1.55 |
| FbHdp2015 | 6.25 | 3.79 | 1.65 | 4.41 | 3.04 | 1.45 |
| search | 4.76 | 3.53 | 1.35 | 3.80 | 3.01 | 1.26 |
| mining | 2.05 | 1.93 | 1.06 | 2.08 | 2.01 | 1.03 |

Analyzing left half of the chart, respectively **AliStorage** and **Hadoop** workloads, we notice that, under **Lossless RDMA**, they experience severe tail latencies under oblivious routing schemes. For both workloads, fecmp and letflow suffer high p99 FCTs slowdowns, performing quite identical, because flowlet 100 microseconds timeout is too large to trigger flowlet splits for such dense rapid traffic. While conga improves on this baseline moderately, ConWeave consistently achieves the lowest slowdown, dropping the tail latency to 4.01 for AliStorage and 3.79 for Hadoop. Moving to **IRN RDMA**, the overall FCT slowdowns drop substantially across all schemes due to Selective-Repeat's tolerance for out-of-order packets, but the relative performance ordering remains untouched. 

When we transition to the **Mining** workload, the performance profile changes dramatically since all load balancing schemes collapse to a flat 2.0 under both flow-control modes and the gap between ConWeave and the others completely vanishes. This convergence is directly explained by the workload's flow size distribution. Because 80% of Mining flows are smaller than 10KB, at most 10 packets considering our 1KB packet payload size, they transmit at 100 Gbps in well under a microsecond. These flows complete almost instantaneously, acting as single, indivisible flowlets that are too brief to accumulate relative queuing delay, even if fecmp hashes them into a suboptimal path. ConWeave's routing decision window operates in the order of microseconds, leaving no timeframe in which detecting and rerouting around congestion could actually help before the flow has already finished. The **Search** workload occupies an intermediate position, showing more differentiation than Mining but less than AliStorage (a 1.35 ratio under Lossless). This occurs because Search has a strict flow-size floor of 9KB, meaning it completely lacks the ultra-tiny sub-1KB messages present in Hadoop or Mining, allowing for slightly more queuing exposure at the edge, though the exact mechanism remains complex.
Ultimately, the short-flow data reveals a critical learning: load-balancing scheme choice matters in proportion to how long a mice flow actually spends exposed to queuing.

### Long flows

<center>
  <div style="display:inline-block; width:100%;">
    <img
      alt=""
      src="figures/BarChart_Dynamic_Load50_leaf_long.png"
      style="width:100%"
      />
    <p>p99 FCT slowdown, long messages (>100KB), leaf-spine topology, 50% load. </p>
  </div>
</center>

| Workload | Lossless ECMP | Lossless ConWeave | Ratio (ECMP/ConWeave) | IRN ECMP | IRN ConWeave | Ratio (ECMP/ConWeave)
|---|---|---|---|---|---|---|
| AliStorage2019 | 18.30 | 9.82 | 1.86 | 16.59 | 7.88 | 2.10 |
| FbHdp2015 | 18.18 | 9.34 | 1.95 | 16.83 | 9.42 | 1.79 |
| search | 20.90 | 9.03 | 2.32 | 16.36 | 8.31 | 1.97 |
| mining | 10.44 | 5.80 | 1.80 | 12.19 | 7.05 | 1.73 |

Analyzing left half of the chart, respectively **AliStorage** and **Hadoop** workloads, long flows show that an extended network presence guarantees severe queuing. Under Lossless RDMA, ECMP suffers massive slowdowns (18.30 for AliStorage, 18.18 for Hadoop). LetFlow again mimics ECMP. Conga performs slightly better, but ConWeave drastically cuts the tail latency in half. Transitioning to the IRN RDMA results for these workloads, the slowdowns decrease slightly, but ConWeave continues to dominate. Analyzing **Mining** and **Search** workload, the table results confirm our previous hypothesis that transmission brevity was the primary cause of the Mining and Search performance collapses. The Mining long-flow ratio (1.80) closely matches the other workloads, confirming its earlier collapse was entirely driven by its sub-10KB majority. More strikingly, the Search workload completely inverts its behavior. While it showed the weakest short-flow differentiation, it now exhibits the strongest long-flow gap of all four workloads (a massive 2.32 ratio under Lossless RDMA). Finally, we observe a unique anomaly in the IRN Mining results on the far right: Mining is the only workload where switching to IRN flow control actually increases the absolute long-flow FCT slowdown compared to Lossless RDMA (ECMP degrading from 10.44 to 12.19). We theorize this is caused by an unfavorable interaction between loss-based retransmissions and Mining's extremely heavy-tailed elephant distribution.

### 5.2.2 Fat-tree fixed

### Short flows

<center>
  <div style="display:inline-block; width:100%;">
    <img
      alt="ConWeave Workload Sensitivity (fat, 50% Load, short)"
      src="figures/BarChart_Dynamic_Load50_fat_short.png"
      style="width:100%"
      />
    <p>p99 FCT slowdown, short messages (<=100KB), fat tree topology, 50% load.</p>
  </div>
</center>

| Workload | Lossless ECMP | Lossless ConWeave | Ratio (ECMP/ConWeave) | IRN ECMP | IRN ConWeave | Ratio (ECMP/ConWeave) |
|---|---|---|---|---|---|---|
| AliStorage2019 | 13.76 | 5.66 | 2.43 | 6.26 | 3.73 | 1.68 |
| FbHdp2015 | 7.32 | 4.62 | 1.58 | 5.07 | 3.62 | 1.40 |
| mining | 1.98 | 1.86 | 1.06 | 1.97 | 1.89 | 1.04 |
| search | 4.69 | 3.72 | 1.26 | 3.98 | 3.29 | 1.21 |

Analyzing left half of the charts, respectively **AliStorage** and **Hadoop** workloads, we notice that the added topology depth heavily amplifies the penalties for inefficient routing. Looking at Lossless RDMA, fecmp suffers even higher slowdowns, jumping from 8.71 in the leaf-spine to 13.76 for AliStorage. Letflow, again, performs nearly identically to fecmp, confirming that flowlet-switching completely fails in paced RDMA traffic. Under IRN RDMA, the slowdowns compress due to Selective Repeat, but the ranking remains identical. Because oblivious schemes trap short flows on bad paths, ConWeave's active monitoring yields a substantial advantage for AliStorage.
Moving to the right side of the chart, respectively **Mining** and **Search** workloads, we see this differentiation pattern break exactly as it did in the leaf-spine topology. For Mining the slowdown collapses to a flat 1.8 to 2.0 across all schemes under both flow control modes. This proves that topology depth does not override the fundamental law of flow size. The sub-10KB mice flows traverse the 3-tier Fat-Tree so rapidly that the added network hops do not allow them to accumulate relative queuing delay before finishing. Search remains an intermediate case, showing slight differentiation  but still heavily bounded by its relatively brief transmission times.

### Long flows

<center>
  <div style="display:inline-block; width:100%;">
    <img
      alt="ConWeave Workload Sensitivity (fat, 50% Load, long)"
      src="figures/BarChart_Dynamic_Load50_fat_long.png"
      style="width:100%"
      />
    <p>p99 FCT slowdown, long messages (>100KB), fat-tree topology, 50% load.</p>
  </div>
</center>

| Workload | Lossless ECMP | Lossless ConWeave | Ratio (ECMP/ConWeave) | IRN ECMP | IRN ConWeave | Ratio (ECMP/ConWeave) |
|---|---|---|---|---|---|---|
| AliStorage2019 | 24.59 | 12.35 | 1.99 | 25.62 | 11.52 | 2.22 |
| FbHdp2015 | 39.19 | 11.37 | 3.45 | 26.72 | 12.05 | 2.22 |
| mining | 8.07 | 6.40 | 1.26 | 10.96 | 6.76 | 1.62 |
| search | 31.84 | 10.53 | 3.02 | 25.32 | 10.30 | 2.46 |

Examining the left half of the chart, respectively **AliStorage** and **Hadoop** workloads, the Fat-Tree's depth exposes massive vulnerabilities in traditional schemes. The most striking discovery is the catastrophic degradation of ECMP and LetFlow for the Hadoop workload. Under Lossless RDMA, fecmp's slowdown spikes to 39.19. Because Hadoop is flooded with highly concurrent, tiny flows, oblivious hashing creates severe micro-blockages in the links of the Fat-Tree. When long flows are blindly hashed into these core blockages, they suffer massively. ConWeave successfully weaves around these multi-tier blockages, yielding an immense 3.45 performance ratio over ECMP. IRN RDMA reduces this absolute peak (ECMP drops to 26.72), but ConWeave still aggressively outperforms the baselines. On the right half of the chart, respectively **Mining** and **Search** workloads, the performance gap between schemes is completely restored for Mining's 20% elephant tail, confirming that large flows always benefit from active monitoring, even in a Fat-Tree. However, the Search inversion we identified previously is dramatically exaggerated here. Its long flows experience an incredible 3.02 improvement ratio over Lossless fecmp. Furthermore, evaluating the raw data, we discover a unique anomaly: Conga actually underperforms ECMP for Search long flows (Lossless: 34.31 vs 31.84; IRN: 27.75 vs 25.32). This is the only instance where a congestion-aware scheme performs worse than simple hashing. Conga's reliance on global path utilization makes actively incorrect routing choices under these specific conditions, whereas ConWeave successfully mitigates the core congestion. Finally, the Fat-Tree data perfectly replicates the anomalous IRN behavior for Mining: it remains the only workload where activating IRN increases the absolute long-flow slowdown compared to Lossless (fecmp degrading from 8.07 to 10.96).

## 5.3 AI Distributed Training Experiment

RDMA is also used inside **AI training clusters**, where GPUs exchange gradients and activations via RoCEv2 during distributed training. Yet every workload evaluated in the original paper is not drawn from AI training itself. For this reason we chose to construct a **workload of our own** that attempts to **capture what makes AI training traffic structurally different**: very large, concurrent elephant flows produced by GPU-to-GPU synchronization (e.g., all-to-all), rather than the many small, independent request/response flows typical of storage or web traffic.

### 5.3.1 Flow-size distribution

We constructed a CDF describing an **AI-training-like flow-size distribution** (concentrating the bulk of traffic mass between 1MB and 128MB, approximating gradient-chunk sizes seen in real training jobs) and fed it through the repository's existing traffic generator pipeline, exactly as the paper does for AliStorage. 
We ran this workload against all four load-balancing schemes (fecmp, letflow, conga, ConWeave) under both Lossless RDMA and IRN RDMA at 50% load, on the standard leaf-spine topology.

<center>
  <div style="display:inline-block; width:42%;">
    <img
      alt=""
      src="figures/AVG_TOPO_leaf_spine_128_100G_OS2_LOAD_50_CDF_ai_training_FC_Lossless.png"
      style="width:100%"
      />
    <p>Avg. FCT Slowdown vs. Flow Size, leaf-spine topology, lossless flow control, 50% average load.</p>
  </div>
  <div style="display:inline-block; width:42%; padding-left: 1em">
    <img
      alt=""
      src="figures/P99_TOPO_leaf_spine_128_100G_OS2_LOAD_50_CDF_ai_training_FC_Lossless.png"
      style="width:100%"
      />
    <p>p99 FCT Slowdown vs. Flow Size, leaf-spine topology, lossless flow control, 50% average load.</p>
  </div>
  <div style="display:inline-block; width:42%; padding-left: 1em">
    <img
      alt=""
      src="figures/AVG_TOPO_leaf_spine_128_100G_OS2_LOAD_50_CDF_ai_training_FC_IRN.png"
      style="width:100%"
      />
    <p> Avg. FCT Slowdown vs. Flow Size, leaf-spine topology, IRN flow control, 50% average load.</p>
  </div>
  <div style="display:inline-block; width:42%; padding-left: 1em">
    <img
      alt=""
      src="figures/P99_TOPO_leaf_spine_128_100G_OS2_LOAD_50_CDF_ai_training_FC_IRN.png"
      style="width:100%"
      />
    <p>p99 FCT Slowdown vs. Flow Size, leaf-spine topology, IRN flow control, 50% average load.</p>
  </div>
</center>

The results showed all four schemes performing within a narrow band of each other, and, unexpectedly, **ConWeave exhibits no significant separation from ECMP**. Inspecting how the traffic is generated, we identified that **each flow is generated independently**, using a Poisson process for inter-arrival timing and a uniformly random destination host per flow, with no coordination in either timing or destination. This means that while we successfully changed **how large each flow is**, we did not change **how flows arrive relative to one another**, the **underlying arrival process remained identical to the one used for AliStorage**. **Real AI collective operations** are the opposite of this: **every** participating **GPU sends simultaneously**, in synchronized rounds, **to a specific, predetermined neighbor, not at independently random times to random partners**. ConWeave's rerouting advantage comes specifically from exploiting asymmetric, path-specific congestion; a workload whose congestion is spread uniformly across time and destination pairs, as ours was, gives ConWeave little structure to exploit. We therefore consider this first result incorrect because we are changing only the flow-size distribution, without changing the arrival/coordination pattern. In conclusion, this is **insufficient to fairly test** whether **ConWeave helps under real AI workloads**.

### 5.3.2 Synchronized all-to-all collective traffic

To isolate the effect explained above, we replaced our previous solution with a **purpose-built traffic generator** that constructs collective communication patterns directly from their communication semantics, rather than approximating them through a background flow-size distribution layered onto Poisson arrivals.

We focus this second experiment on an **all-to-all** pattern, representative of operations such as Mixture-of-Experts dispatch/combine or any bandwidth-bound collective operating at a fixed message size. In a single all-to-all round, every one of the n participating hosts sends a distinct, equally sized chunk to every other host simultaneously, producing n(n-1) flows that all share the same start time. This gives us the coordinated, synchronized-burst structure that the previous attempt lacked, while also offering a convenient experimental axis: because every flow in one round is exactly the same size by construction, we can treat that size as a controlled independent variable and sweep it directly. We chose to sweep four flow sizes, 512 KB, 1 MB, 2 MB, and 4 MB, spanning roughly an order of magnitude. We are not asserting that these four values reproduce the exact flow-size distribution of any specific production training cluster, since real deployments vary enormously by model architecture, parallelism strategy, and hardware generation; instead, we are asking a narrower, well-posed question: **does synchronized, same size collective traffic change how these load-balancing schemes behave relative to the paper's CDF-based traffic, and if so, does that behavior hold consistently as flow size grows?** For each (flow size, load-balancing scheme) pair, we run one complete ns-3 simulation consisting of a single all-to-all round among all n=128 hosts of the leaf-spine-128-100G topology, and take that run's own average FCT slowdown as one point on the resulting curve, repeating the full sweep across all four load-balancing schemes (fecmp, letflow, conga, ConWeave) and both congestion-control regimes evaluated elsewhere in this report (lossless PFC and IRN).

Because every flow in a given run is identical in size, this experiment does not reuse the repository's existing FCT-bucketing analysis, which is designed for heterogeneous CDF traffic; instead, each run's average slowdown is read directly from its own FCT output, giving one point per (flow size, scheme) pair rather than a re-bucketed distribution. 

All files related to this experiment can be found on the repository under the directory `ai_traffic_code`.

### All To All - Lossless RDMA

<center>
  <div style="display:inline-block; width:42%;">
    <img
      alt=""
      src="figures/ai_avg_lossless.png"
      style="width:100%"
      />
    <p>Avg. FCT Slowdown vs. Flow Size, leaf-spine topology, lossless flow control, AI distributed all to all traffic.</p>
  </div>
  <div style="display:inline-block; width:42%; padding-left: 1em">
    <img
      alt=""
      src="figures/ai_p99_lossless.png"
      style="width:100%"
      />
    <p>p99 FCT Slowdown vs. Flow Size, leaf-spine topology, lossless flow control, AI distributed all to all traffic.</p>
</center>

Under lossless RDMA, the two panels tell a fairly consistent and, frankly, counter-intuitive story: across every flow size we swept, plain fecmp delivers the lowest average FCT slowdown and, even more strikingly, the lowest p99 slowdown, sitting well below LetFlow, ConWeave, and especially Conga, which blows up toward 300–320 at the tail. This runs against the intuition we walked in with, namely that congestion-aware schemes should always beat static hashing once traffic gets bursty; here the opposite happens, and we think the explanation lies in the very symmetry we engineered into the experiment. Because an all-to-all round has every one of the 128 hosts sending an identical-sized chunk to every other host at exactly the same instant, the fabric is not congested in a few hot spots that an adaptive scheme could route around: it is uniformly saturated everywhere, all at once. In that regime there is no asymmetry left for flowlet switching or per-flow congestion feedback to exploit, so the reactive rerouting performed by Conga and LetFlow, and the packet-level reordering buffering used by ConWeave, adds pure overhead: rerouting decisions lag behind a congestion signal that is already global, and any resulting packet reordering interacts badly with PFC's pause mechanism, amplifying head-of-line blocking rather than relieving it. ECMP's static, per-flow hashing avoids all of that machinery entirely. It never reorders packets and never chases a moving congestion signal, so it simply rides out the synchronized burst more gracefully. We want to flag this honestly as a partial surprise rather than a clean confirmation of our hypothesis: we **expected the adaptive schemes to at least match ECMP** here, and instead **we found a regime where their core mechanism seems to work against them**, which we think is itself a useful finding worth reporting rather than discarding.

### All To All - IRN RDMA

<center>
  <div style="display:inline-block; width:42%;">
    <img
      alt=""
      src="figures/ai_avg_irn.png"
      style="width:100%"
      />
    <p>Avg. FCT Slowdown vs. Flow Size, leaf-spine topology, irn flow control, AI distributed all to all traffic.</p>
  </div>
  <div style="display:inline-block; width:42%; padding-left: 1em">
    <img
      alt=""
      src="figures/ai_p99_irn.png"
      style="width:100%"
      />
    <p>p99 FCT Slowdown vs. Flow Size, leaf-spine topology, irn flow control, AI distributed all to all traffic.</p>
</center>

Under IRN, the four schemes behave far more similarly to one another than they did under lossless PFC: average FCT slowdown falls monotonically from roughly 220–280 at 512 KB down to a tight band around 220–230 at 4 MB, with all four curves converging almost on top of each other by the largest flow size; a sharp contrast to the lossless case, where ECMP maintained a clear, growing lead. This convergence makes sense once we remember what IRN actually changes: by replacing PFC's pause with selective packet-level retransmission, IRN removes the very mechanism that was letting ECMP's reordering-free hashing shine before, so the penalty that adaptive rerouting and packet reordering used to pay under lossless PFC largely disappears, and the schemes end up competing on much closer terms. The p99 tail tells a more interesting, partially mixed story: at the smallest flow size ECMP actually has the worst tail despite a competitive average, suggesting that under synchronized, uniformly-saturating bursts its static hashing occasionally sends multiple hot flows down the same path with no adaptive mechanism to correct it, and only as flow size grows past 1 MB does ECMP's tail fall in line with, and briefly beat, the others, before ConWeave and Conga pull ahead again at 2–4 MB. We see this as a partial rather than a clean result: we had **hypothesized IRN would simply reproduce the lossless ordering with less spread**, and instead **we found a regime where ECMP's average-case strength does not carry over cleanly to its tail behavior**, which we think is worth reporting honestly as an open question, since it suggests the interaction between load-balancing scheme and congestion-control mechanism is more entangled than either factor alone would predict.


# 6. Reproducibility Assessment of the Paper

At a high level, the methodology described in the paper is mathematically and conceptually clear. The authors have explained the theoretical foundations of ConWeave, the differences between Lossless RDMA and IRN, and the rationale for using specific workloads like Alistorage.

Overall, the reproduction of the software simulation components of this paper was highly accessible, largely due to the authors providing a well documented artifact. However, reproducing the full scope of the paper's claims entails differing levels of difficulty depending on the environment (software vs. hardware) and the specific workloads tested.

## 6.1 Methodology Clarity and Artifact Usability

The methodology was clearly described, and the provided artifact was exceptionally usable for simulation purposes. Specifically:

- **Configuration and Flexibility:** The provided simulation environment was highly flexible. The authors included an `autorun.sh` script that made it easy to modify high-level parameters like the topology, network load, and runtime. Furthermore, the core execution script (`run.py`) included extensive parseable arguments, each accompanied by detailed `help` descriptions, leaving virtually no ambiguity regarding parameter configurations.
- **Setup and Data Organization:** Cloning and compiling the repository (`ns-3.19`) was straightforward thanks to a highly detailed `README` guide, resulting in zero configuration or dependency issues. Data extraction was equally intuitive; the simulation automatically generated a unique ID folder in the `mix/output/` directory for every run, keeping the raw Flow Completion Time logs (`_out_fct.txt`) and other telemetry flawlessly organized. 
- **Missing Components:** While the core simulation artifact was robust, it lacked several analytical and generation tools required for our reproduction. We wrote custom plotting scripts to generate Figure 16 from the original paper, and extended the plotting dictionary to support the Fat-Tree K=8 topology, which was not natively included. The released artifact also implemented only DCQCN as a congestion control protocol; a comparison across multiple congestion control algorithms was therefore outside the scope of what the codebase supported out of the box. Finally, the traffic-generation script's handling of the Mining workload was incomplete relative to what the workload definition required, which we had to address before simulations could run correctly.

## 6.2 Reproduction Difficulty

As mentioned in Section 3, while setting up the code was easy, *executing* the reproduction at scale presented logistical challenges due to hardware resource constraints. The `ns-3` simulation is strictly single-threaded; a single run completely saturates one CPU core and consumes approximately 1.1 to 2.0 GB of RAM. Due to our limited compute resources, we were unable to comfortably execute runs in parallel, forcing a sequential execution strategy that significantly increased the total time required to gather all data points.
Moreover, the original paper validates ConWeave not just in NS-3, but also on a physical hardware testbed utilizing Intel Tofino programmable switches and Mellanox ConnectX RNICs. Reproducing this physical hardware component was impossible for us, as it requires access to highly specialized data center equipment. 

# 7. Conclusion

Across our reproduction and its extensions, we confirm ConWeave's central claim while uncovering boundary conditions the original evaluation doesn't surface. On the paper's own leaf-spine setup we reproduce both the reported ordering and, in most panels, the reported magnitudes, with our Figure 14 and 16 reproductions confirming that ConWeave's gains come from genuinely better load spreading at minimal buffer cost. Moving to fat-tree (k=8) preserves ConWeave's ranking everywhere but reveals workload-dependent sensitivity, most notably Hadoop's tail slowdown more than doubling. Our clearest result is that ConWeave's advantage is conditional on flow duration relative to decision latency rather than flow size alone: it holds wherever flows queue long enough for sub-RTT monitoring to act, and collapses for very short flows where no scheme can react in time, though deep topology congestion can restore or amplify the advantage in ways a single leaf-spine evaluation would miss. For AI collective traffic, a purpose-built all-to-all generator revealed a genuine limitation rather than a reproduction failure: under Lossless RDMA, plain ECMP beats every adaptive scheme including ConWeave, because a perfectly symmetric, saturating burst leaves no asymmetric signal to exploit, turning ConWeave's mechanisms into pure overhead. Overall, ConWeave's advantage is real, reproducible, and in some cases even strengthens on deeper topologies, but it is bounded by flow duration relative to decision latency and does not transfer cleanly to synchronized collective traffic, pointing to an open problem the original evaluation could not have surfaced.