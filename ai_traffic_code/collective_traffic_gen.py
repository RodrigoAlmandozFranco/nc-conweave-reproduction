#!/usr/bin/env python3
"""
AI collective-communication traffic generator for conweave-ns3.
Generates a flow file (ring all-reduce / all-to-all) as a structured
alternative to traffic_gen.py's random CDF-based flows.
 
Note: this is an OPEN-LOOP approximation. Round start times are
pre-computed assuming ideal completion + margin; real (closed-loop)
rounds only start once the previous one truly finishes. If measured
FCT exceeds round_duration, increase --margin and regenerate.
"""

import argparse
import json
import sys


def read_host_ids(topo_path):
    """Parse topology file header -> return sorted list of host node IDs
    (all node IDs not listed as switches). Switch IDs are read explicitly,
    not assumed contiguous."""
    with open(topo_path) as f:
        header = f.readline().split()
        node_num, switch_num = int(header[0]), int(header[1])
        switch_ids = set(int(x) for x in f.readline().split())
    if len(switch_ids) != switch_num:
        raise ValueError(
            f"Topology header says {switch_num} switches but line 2 lists "
            f"{len(switch_ids)} IDs -- topology file is malformed: {topo_path}")
    return sorted(set(range(node_num)) - switch_ids)


def ring_allreduce_flows(node_ids, tensor_bytes, bw_gbps, start_time, margin=1.4):
    """Ring all-reduce: 2*(n-1) rounds, each node forwards one chunk to
    its ring successor. Chunk = tensor_bytes // n """
    n = len(node_ids)
    chunk = tensor_bytes // n
    bw_bps = bw_gbps * 1e9
    round_duration = (chunk * 8 / bw_bps) * margin
    flows = []
    n_rounds = 2 * (n - 1)
    for r in range(n_rounds):
        t = start_time + r * round_duration
        for i in range(n):
            src = node_ids[i]
            dst = node_ids[(i + 1) % n]
            flows.append((src, dst, chunk, t))
    total_duration = n_rounds * round_duration
    return flows, total_duration


def all_to_all_flows(node_ids, tensor_bytes, start_time, bw_gbps, margin=1.0, chunk_bytes=None):
    """Single all-to-all round (e.g. MoE dispatch/combine): every node
    sends a distinct chunk to every other node at the same start_time
    -> n*(n-1) flows (O(n^2), grows fast with n).
 
    chunk_bytes: bypasses tensor_bytes // (n-1) derivation for an exact,
    reproducible chunk size (used in flow-size sweeps).
 
    duration returned here = aggregate bytes leaving one NIC this round
    (all n-1 outgoing chunks combined), since they share the NIC's
    bandwidth. It is only used to schedule the *next* --repeats call, and
    has no effect on correctness when --repeats == 1. margin similarly
    only matters when repeats > 1; use --simul_time on run_AI.py for
    drain headroom instead."""
    
    n = len(node_ids)
    if chunk_bytes is not None:
        chunk = chunk_bytes
        tensor_bytes = chunk * (n - 1)  # recompute for duration consistency
    else:
        chunk = tensor_bytes // (n - 1)
    flows = []
    for i in range(n):
        for j in range(n):
            if i == j:
                continue
            flows.append((node_ids[i], node_ids[j], chunk, start_time))
    bw_bps = bw_gbps * 1e9
    duration = (tensor_bytes * 8 / bw_bps) * margin  # aggregate per-NIC bytes, not one chunk
    return flows, duration


def write_flow_file(flows, path, pg=3):
    """Write <n_flows> header + one 'src dst pg size_bytes start_time' line per flow."""
    with open(path, "w") as f:
        f.write(f"{len(flows)}\n")
        for (src, dst, size, t) in flows:
            f.write(f"{src} {dst} {pg} {size} {t:.9f}\n")


def write_meta_file(flow_path, start_time, end_time, mode, n_gpus, tensor_mb,
                     margin, repeats, n_flows):
    """Write <flow_path>.meta.json with the actual schedule duration, so run_AI.py 
    can size --simul_time correctly."""
    meta_path = flow_path + ".meta.json"
    with open(meta_path, "w") as f:
        json.dump({
            "start_time_s": start_time,
            "end_time_s": end_time,
            "total_duration_s": end_time - start_time,
            "mode": mode,
            "n_gpus": n_gpus,
            "tensor_mb": tensor_mb,
            "margin": margin,
            "repeats": repeats,
            "n_flows": n_flows,
        }, f, indent=2)
    return meta_path


def main():
    p = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--mode", choices=["ring_allreduce", "all_to_all"], required=True)
    p.add_argument("--n_gpus", type=int, required=True,
                   help="number of participating nodes (subset of your host pool)")
    p.add_argument("--node_offset", type=int, default=0,
                   help="index into the host-ID list (not a raw ns-3 node ID) of the "
                        "first participating host; ignored if --topo is given, in which "
                        "case host IDs are read directly from the topology file")
    p.add_argument("--topo", default=None,
                   help="path to the ns-3 topology file. If given, host node IDs are "
                        "parsed from it directly (recommended) instead of assuming a "
                        "contiguous [node_offset, node_offset+n_gpus) range, which is "
                        "NOT guaranteed to be all-host IDs on every topology.")
    p.add_argument("--tensor_mb", type=float, default=256.0,
                   help="tensor size per collective call, in MB (e.g. gradient bucket size). "
                        "Ignored for --mode all_to_all if --flow_size_bytes is also given.")
    p.add_argument("--flow_size_bytes", type=int, default=None,
                   help="all_to_all ONLY: exact per-flow chunk size in bytes, bypassing the "
                        "tensor_mb -> tensor_bytes // (n-1) derivation (which loses precision "
                        "to float/int rounding). Use this for flow-size-sweep experiments where "
                        "you need an exact, reproducible x-axis value. Not supported for "
                        "ring_allreduce (its chunk size follows the same tensor_bytes // n "
                        "derivation; add the equivalent bypass there if you need it).")
    p.add_argument("--bw_gbps", type=float, default=100.0)
    p.add_argument("--start_time", type=float, default=2.0,
                   help="must match flowgen_start_time used elsewhere (default 2.0 in run.py)")
    p.add_argument("--repeats", type=int, default=1,
                   help="number of back-to-back collective calls (e.g. training steps)")
    p.add_argument("--gap", type=float, default=0.0005,
                   help="idle gap between repeated collective calls, seconds")
    p.add_argument("--margin", type=float, default=1.0,
                   help="ring_allreduce: safety margin on round duration, gates when the next "
                        "round starts -- tune empirically, increase if a round's actual FCT "
                        "exceeds round_duration. all_to_all with --repeats 1 (recommended for "
                        "flow-size sweeps): has NO effect on correctness, since there is no "
                        "next round to gate; control drain headroom via --simul_time on "
                        "run_AI.py instead. Default 1.0 (no inflation).")
    p.add_argument("--out", required=True)
    args = p.parse_args()

    if args.topo:
        host_ids = read_host_ids(args.topo)
        if args.n_gpus > len(host_ids):
            sys.exit(f"ERROR: --n_gpus {args.n_gpus} exceeds available hosts "
                      f"({len(host_ids)}) in topology {args.topo}")
        if args.node_offset + args.n_gpus > len(host_ids):
            sys.exit(f"ERROR: --node_offset {args.node_offset} + --n_gpus "
                      f"{args.n_gpus} exceeds available hosts ({len(host_ids)})")
        node_ids = host_ids[args.node_offset:args.node_offset + args.n_gpus]
    else:
        # Fallback: assumes raw ns-3 IDs [node_offset, node_offset+n_gpus) are
        # ALL valid host IDs. True on leaf-spine topologies where hosts occupy
        # a contiguous low ID range, but NOT guaranteed in general -- pass
        # --topo whenever possible instead of relying on this.
        node_ids = list(range(args.node_offset, args.node_offset + args.n_gpus))

    if args.flow_size_bytes is not None and args.mode != "all_to_all":
        sys.exit("ERROR: --flow_size_bytes is only supported for --mode all_to_all "
                 "(ring_allreduce's chunk size derivation isn't wired up for it yet).")

    tensor_bytes = int(args.tensor_mb * 1e6)

    all_flows = []
    t = args.start_time
    for step in range(args.repeats):
        if args.mode == "ring_allreduce":
            flows, duration = ring_allreduce_flows(
                node_ids, tensor_bytes, args.bw_gbps, t, args.margin)
        else:
            flows, duration = all_to_all_flows(
                node_ids, tensor_bytes, t, args.bw_gbps, args.margin,
                chunk_bytes=args.flow_size_bytes)
        all_flows.extend(flows)
        t += duration + args.gap

    write_flow_file(all_flows, args.out)
    meta_path = write_meta_file(args.out, args.start_time, t, args.mode, len(node_ids),
                                 args.tensor_mb, args.margin, args.repeats, len(all_flows))

    total_bytes = sum(f[2] for f in all_flows)
    print(f"mode={args.mode}  n_gpus={args.n_gpus}  repeats={args.repeats}")
    print(f"Participating host IDs: {node_ids[0]}..{node_ids[-1]} "
          f"({len(node_ids)} nodes{', from --topo' if args.topo else ', assumed contiguous'})")
    print(f"Wrote {len(all_flows)} flows, {total_bytes / 1e6:.1f} MB total")
    print(f"Time span: {args.start_time:.6f}s -> {t:.6f}s "
          f"(set FLOW_LAUNCH_END_TIME / SIMULATOR_STOP_TIME in config.txt accordingly)")
    print(f"Wrote schedule metadata: {meta_path}")


if __name__ == "__main__":
    main()
