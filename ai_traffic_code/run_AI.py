#!/usr/bin/python3
from genericpath import exists
import subprocess
import os
import time
from xmlrpc.client import boolean
import numpy as np
import copy
import shutil
import random
import json
from datetime import datetime
import sys
import argparse
from datetime import date

# randomID
# NOTE: random.seed() only accepts None/int/float/str/bytes/bytearray as of
# Python 3.11 (it used to silently hash() anything hashable, including a
# datetime -- that now raises TypeError). Seed with a float timestamp instead.
random.seed(datetime.now().timestamp())
MAX_RAND_RANGE = 1000000000

# config template
config_template = """TOPOLOGY_FILE config/{topo}.txt
FLOW_FILE config/{flow}.txt

FLOW_INPUT_FILE mix/output/{id}/{id}_in.txt
CNP_OUTPUT_FILE mix/output/{id}/{id}_out_cnp.txt
FCT_OUTPUT_FILE mix/output/{id}/{id}_out_fct.txt
PFC_OUTPUT_FILE mix/output/{id}/{id}_out_pfc.txt
QLEN_MON_FILE mix/output/{id}/{id}_out_qlen.txt
VOQ_MON_FILE mix/output/{id}/{id}_out_voq.txt
VOQ_MON_DETAIL_FILE mix/output/{id}/{id}_out_voq_per_dst.txt
UPLINK_MON_FILE mix/output/{id}/{id}_out_uplink.txt
CONN_MON_FILE mix/output/{id}/{id}_out_conn.txt
EST_ERROR_MON_FILE mix/output/{id}/{id}_out_est_error.txt

QLEN_MON_START {qlen_mon_start}
QLEN_MON_END {qlen_mon_end}
SW_MONITORING_INTERVAL {sw_monitoring_interval}

FLOWGEN_START_TIME {flowgen_start_time}
FLOWGEN_STOP_TIME {flowgen_stop_time}
BUFFER_SIZE {buffer_size}

CC_MODE {cc_mode}
LB_MODE {lb_mode}
ENABLE_PFC {enabled_pfc}
ENABLE_IRN {enabled_irn}

CONWEAVE_TX_EXPIRY_TIME {cwh_tx_expiry_time}
CONWEAVE_REPLY_TIMEOUT_EXTRA {cwh_extra_reply_deadline}
CONWEAVE_PATH_PAUSE_TIME {cwh_path_pause_time}
CONWEAVE_EXTRA_VOQ_FLUSH_TIME {cwh_extra_voq_flush_time}
CONWEAVE_DEFAULT_VOQ_WAITING_TIME {cwh_default_voq_waiting_time}

ALPHA_RESUME_INTERVAL 1
RATE_DECREASE_INTERVAL 4
CLAMP_TARGET_RATE 0
RP_TIMER 300 
FAST_RECOVERY_TIMES 1
EWMA_GAIN {ewma_gain}
RATE_AI {ai}Mb/s
RATE_HAI {hai}Mb/s
MIN_RATE 100Mb/s
DCTCP_RATE_AI {dctcp_ai}Mb/s

ERROR_RATE_PER_LINK 0.0000
L2_CHUNK_SIZE 4000
L2_ACK_INTERVAL 1
L2_BACK_TO_ZERO 0

RATE_BOUND 1
HAS_WIN {has_win}
VAR_WIN {var_win}
FAST_REACT {fast_react}
MI_THRESH {mi}
INT_MULTI {int_multi}
GLOBAL_T 1
U_TARGET 0.95
MULTI_RATE 0
SAMPLE_FEEDBACK 0

ENABLE_QCN 1
USE_DYNAMIC_PFC_THRESHOLD 1
PACKET_PAYLOAD_SIZE 1000

LINK_DOWN 0 0 0
KMAX_MAP {kmax_map}
KMIN_MAP {kmin_map}
PMAX_MAP {pmax_map}
LOAD {load}
RANDOM_SEED 1
"""

# LB/CC mode matching
cc_modes = {
    "dcqcn": 1,
    "hpcc": 3,
    "timely": 7,
    "dctcp": 8,
}

lb_modes = {
    "fecmp": 0,
    "drill": 2,
    "conga": 3,
    "letflow": 6,
    "conweave": 9,
}

topo2bdp = {
    "leaf_spine_128_100G_OS2": 104000,
    "fat_k8_100G_OS2": 156000,
}

FLOWGEN_DEFAULT_TIME = 2.0


def main():
    # make directory if not exists
    isExist = os.path.exists(os.getcwd() + "/mix/output/")
    if not isExist:
        os.makedirs(os.getcwd() + "/mix/output/")
        print("The new directory is created - {}".format(os.getcwd() + "/mix/output/"))

    parser = argparse.ArgumentParser(description='run simulation')
    parser.add_argument('--cc', dest='cc', action='store', default='dcqcn')
    parser.add_argument('--lb', dest='lb', action='store', default='fecmp')
    parser.add_argument('--pfc', dest='pfc', action='store', type=int, default=1)
    parser.add_argument('--irn', dest='irn', action='store', type=int, default=0)
    parser.add_argument('--simul_time', dest='simul_time', action='store', default='0.1')
    parser.add_argument('--buffer', dest="buffer", action='store', default='9')
    parser.add_argument('--netload', dest='netload', action='store', type=int, default=40)
    parser.add_argument('--bw', dest="bw", action='store', default='100')
    parser.add_argument('--topo', dest='topo', action='store', default='leaf_spine_128_100G_OS2')
    parser.add_argument('--enforce_win', dest='enforce_win', action='store', type=int, default=0)
    parser.add_argument('--sw_monitoring_interval', dest='sw_monitoring_interval', action='store', type=int, default=10000)
    
    # AI Specific Arguments
    parser.add_argument('--ai_mode', dest='ai_mode', action='store', default='all_to_all')
    parser.add_argument('--ai_n_gpus', dest='ai_n_gpus', action='store', type=int, default=None,
                         help='number of participating hosts for the collective. '
                              'Defaults to ALL hosts in --topo if not given -- set this '
                              'explicitly if you intend a subset of a larger topology.')
    parser.add_argument('--ai_tensor_mb', dest='ai_tensor_mb', action='store', default='128.0')
    parser.add_argument('--ai_flow_size_bytes', dest='ai_flow_size_bytes', action='store', default=None,
                         help='all_to_all ONLY: exact per-flow size in bytes, for flow-size-sweep '
                              'experiments. Bypasses --ai_tensor_mb entirely when given (passed '
                              'through as --flow_size_bytes to collective_traffic_gen.py).')
    parser.add_argument('--ai_margin', dest='ai_margin', action='store', default='2.0')
    parser.add_argument('--ai_repeats', dest='ai_repeats', action='store', default='1')
    parser.add_argument('--ai_gap', dest='ai_gap', action='store', default='0.0005',
                         help='idle gap between repeated collective calls, seconds '
                              '(passed through to collective_traffic_gen.py --gap)')

    args = parser.parse_args()

    # make running ID of this config
    isExist = True
    config_ID = 0
    while (isExist):
        config_ID = str(random.randrange(MAX_RAND_RANGE))
        isExist = os.path.exists(os.getcwd() + "/mix/output/" + config_ID)

    # Printed in a fixed, greppable format so wrapper scripts (e.g. a
    # flow-size sweep that needs to map each run back to a config_ID) don't
    # have to scrape ./mix/.history to find out which ID this run got.
    print(f"CONFIG_ID={config_ID}")

    # input parameters
    cc_mode = cc_modes[args.cc]
    lb_mode = lb_modes[args.lb]

    # Only cc_mode 1 (dcqcn) fills in config_template's CC-specific fields
    # below (RATE_AI/HAI, MI_THRESH, EWMA_GAIN...) -- inherited limitation
    # from upstream conweave-ns3/run.py. Fail early here instead of hitting
    # a NameError later at config-write time.
    if args.cc != "dcqcn":
        raise Exception(
            f"CONFIG ERROR : --cc {args.cc} is not supported yet -- only the dcqcn "
            f"branch of config_template's CC-mode parameters (RATE_AI/RATE_HAI/"
            f"MI_THRESH/EWMA_GAIN/...) is implemented in this script (same limitation "
            f"as upstream conweave-ns3/run.py). Add an hpcc/timely/dctcp branch with "
            f"correct parameter values before using --cc {args.cc}, or run with "
            f"--cc dcqcn.")
    enabled_pfc = int(args.pfc)
    enabled_irn = int(args.irn)
    bw = int(args.bw)
    buffer = args.buffer
    topo = args.topo
    enforce_win = args.enforce_win
    flowgen_start_time = FLOWGEN_DEFAULT_TIME
    flowgen_stop_time = flowgen_start_time + float(args.simul_time)
    sw_monitoring_interval = int(args.sw_monitoring_interval)

    netload = args.netload
    oversub = int(topo.replace("\n", "").split("OS")[-1].replace(".txt", ""))
    assert (int(args.netload) % oversub == 0)
    hostload = int(args.netload) / oversub
    assert (hostload > 0)

    # Sanity checks
    if (args.cc == "timely" or args.cc == "hpcc") and args.lb == "conweave":
        raise Exception("CONFIG ERROR : ConWeave currently does not support RTT-based protocols.")
    if enabled_irn == 1 and enabled_pfc == 1:
        raise Exception("CONFIG ERROR : If IRN is turn-on, then you should turn off PFC.")
    if enabled_irn == 0 and enabled_pfc == 0:
        raise Exception("CONFIG ERROR : Either IRN or PFC should be true.")
    if float(args.simul_time) < 0.005:
        raise Exception("CONFIG ERROR : Runtime must be larger than 5ms.")

    # sniff number of servers
    with open("config/{topo}.txt".format(topo=args.topo), 'r') as f_topo:
        line = f_topo.readline().split(" ")
        n_host = int(line[0]) - int(line[1])

    assert (hostload >= 0 and hostload < 100)

    # Resolve how many hosts actually participate in the collective.
    ai_n_gpus = args.ai_n_gpus if args.ai_n_gpus is not None else n_host
    if ai_n_gpus > n_host:
        raise Exception(f"CONFIG ERROR : --ai_n_gpus {ai_n_gpus} exceeds available "
                         f"hosts ({n_host}) in topology {topo}.")

    # AI-only run = dedicated training cluster, no background CDF traffic,
    # so --netload/hostload has no effect here (kept only because shared
    # code paths validate it, and LOAD is still written to config.txt for
    # plot_fct.py's labeling). Real load knobs for AI traffic are
    # --ai_tensor_mb/--ai_repeats/--ai_margin/--ai_n_gpus/--ai_gap instead.
    if int(args.netload) != 40:  # 40 is the argparse default -- only warn if user set it explicitly
        print(f"NOTE: --netload {args.netload} was set but has no effect on AI traffic "
              f"in this AI-only mode (no background traffic is generated). It is kept "
              f"only as a label in config.txt/.history.")

    if args.ai_flow_size_bytes is not None and args.ai_mode != "all_to_all":
        raise Exception(
            f"CONFIG ERROR : --ai_flow_size_bytes is only supported with --ai_mode "
            f"all_to_all (got --ai_mode {args.ai_mode}).")

    # Encodes every parameter that changes the generated flows (topo, n_gpus,
    # size, bw, margin, repeats, gap) so runs that differ in any of them
    # can't collide on a stale cached flow file. bw matters because it feeds
    # collective_traffic_gen.py's timing math directly; flow_size_bytes (not
    # tensor_mb) is used in the key when set, since that's what actually
    # determines chunk size in that mode.
    if args.ai_flow_size_bytes is not None:
        size_key = f"FSB_{args.ai_flow_size_bytes}"
    else:
        size_key = f"TMB_{args.ai_tensor_mb}"
    ai_flow_name = (f"AI_{args.ai_mode}_TOPO_{topo}_N_{ai_n_gpus}_{size_key}"
                     f"_BW_{bw}_M_{args.ai_margin}_R_{args.ai_repeats}_G_{args.ai_gap}_flow")

    # We set 'cdf' to the ai_flow_name so plot_fct.py neatly categorizes this AI data together in .history!
    cdf = ai_flow_name
    flow = ai_flow_name
    flow_path = os.getcwd() + "/config/" + flow + ".txt"
    meta_path = flow_path + ".meta.json"

    # Check if this exact AI traffic file already exists in config/
    if (exists(flow_path)):
        print(f"Input AI traffic file ({flow}.txt) already exists in cache! Skipping generation.")
        if not exists(meta_path):
            raise RuntimeError(
                f"{flow}.txt is cached but its {os.path.basename(meta_path)} schedule-metadata "
                f"sidecar is missing (e.g. cached by an older collective_traffic_gen.py that didn't "
                f"write it yet). Delete config/{flow}.txt and config/{flow}.txt.meta.json (if present) "
                f"and re-run to regenerate both.")
    else:
        print(f"Generating NEW AI traffic file ({flow}.txt)...")
        # --topo lets the generator read real host IDs instead of assuming
        # a contiguous [0, n_gpus) range.
        cmd = (f"python3 ./traffic_gen/collective_traffic_gen.py --mode {args.ai_mode} "
               f"--n_gpus {ai_n_gpus} --topo config/{topo}.txt --tensor_mb {args.ai_tensor_mb} "
               f"--bw_gbps {bw} --start_time {flowgen_start_time} --repeats {args.ai_repeats} "
               f"--margin {args.ai_margin} --gap {args.ai_gap} --out {flow_path}")
        if args.ai_flow_size_bytes is not None:
            cmd += f" --flow_size_bytes {args.ai_flow_size_bytes}"
        print(cmd)
        ret = os.system(cmd)
        if ret != 0:
            raise RuntimeError(
                f"collective_traffic_gen.py failed (exit code {ret}). Check that "
                f"--ai_n_gpus is valid for this topology and node IDs resolved "
                f"correctly; see its stdout/stderr above for the assertion/error.")

    # Unlike CDF-based traffic, the AI schedule's duration is computed
    # independently (tensor size, rounds, margin, repeats) -- --simul_time
    # can silently be too short, truncating the last round(s) with no
    # warning. Read the sidecar and auto-extend simul_time if needed.
    with open(meta_path) as f:
        ai_meta = json.load(f)
    ai_schedule_duration = ai_meta["total_duration_s"]
    
    required_simul_time = ai_schedule_duration + 0.05
    requested_simul_time = float(args.simul_time)
    if requested_simul_time < required_simul_time:
        print(f"NOTE: --simul_time {requested_simul_time}s is shorter than this AI collective's own "
              f"computed schedule ({ai_schedule_duration:.6f}s, from {os.path.basename(meta_path)}). "
              f"Auto-extending simul_time to {required_simul_time:.6f}s so the last round isn't cut "
              f"off mid-flight. Pass a longer --simul_time yourself if you want extra idle tail beyond "
              f"that.")
        simul_time = required_simul_time
    else:
        simul_time = requested_simul_time
    flowgen_stop_time = flowgen_start_time + simul_time

    # sanity check - bandwidth
    with open("config/{topo}.txt".format(topo=args.topo), 'r') as f_topo:
        first_line = f_topo.readline().split(" ")
        n_host = int(first_line[0]) - int(first_line[1])
        n_link = int(first_line[2])
        i = 0
        for line in f_topo.readlines()[1:]:
            i += 1
            if (i > n_link):
                break
            parsed = line.split(" ")
            if len(parsed) > 2 and (int(parsed[0]) < n_host or int(parsed[1]) < n_host):
                assert (int(parsed[2].replace("Gbps", "")) == int(bw))
    print("All NIC bandwidth is {bw}Gbps".format(bw=bw))

    # ConWeave parameters
    if (lb_mode == 9):
        cwh_extra_reply_deadline = 4
        cwh_path_pause_time = 16
        if "leaf_spine" in topo:
            cwh_extra_voq_flush_time = 16
            cwh_default_voq_waiting_time = 200
            cwh_tx_expiry_time = 300
        elif "fat" in topo and enabled_pfc == 0 and enabled_irn == 1:
            cwh_extra_voq_flush_time = 16
            cwh_default_voq_waiting_time = 300
            cwh_tx_expiry_time = 1000
        elif "fat" in topo and enabled_pfc == 1 and enabled_irn == 0:
            cwh_extra_voq_flush_time = 64
            cwh_default_voq_waiting_time = 600
            cwh_tx_expiry_time = 1000
        else:
            raise Exception("Unsupported ConWeave Parameter Setup")
    else:
        cwh_extra_reply_deadline = 4
        cwh_path_pause_time = 16
        cwh_extra_voq_flush_time = 64
        cwh_default_voq_waiting_time = 400
        cwh_tx_expiry_time = 1000

    # make directory if not exists
    os.makedirs(os.getcwd() + "/mix/output/" + config_ID + "/")
    config_name = os.getcwd() + "/mix/output/" + config_ID + "/config.txt"

    has_win = 0
    var_win = 0
    if (cc_mode == 3 or cc_mode == 8 or enforce_win == 1):
        has_win = 1
        var_win = 1

    # record to history
    simulday = datetime.now().strftime("%m/%d/%y")
    with open("./mix/.history", "a") as history:
        history.write("{simulday},{config_ID},{cc_mode},{lb_mode},{cwh_tx_expiry_time},{cwh_extra_reply_deadline},{cwh_path_pause_time},{cwh_extra_voq_flush_time},{cwh_default_voq_waiting_time},{pfc},{irn},{has_win},{var_win},{topo},{bw},{cdf},{load},{time}\n".format(
            simulday=simulday, config_ID=config_ID, cc_mode=cc_mode, lb_mode=lb_mode,
            cwh_tx_expiry_time=cwh_tx_expiry_time, cwh_extra_reply_deadline=cwh_extra_reply_deadline,
            cwh_path_pause_time=cwh_path_pause_time, cwh_extra_voq_flush_time=cwh_extra_voq_flush_time,
            cwh_default_voq_waiting_time=cwh_default_voq_waiting_time, pfc=enabled_pfc, irn=enabled_irn,
            has_win=has_win, var_win=var_win, topo=topo, bw=bw, cdf=cdf, load=netload, time=simul_time,
        ))

    bdp = int(topo2bdp[topo])

    kmax_map = "6 %d %d %d %d %d %d %d %d %d %d %d %d" % (bw*200000000, 400, bw*500000000, 400, bw*1000000000, 400, bw*2*1000000000, 400, bw*2500000000, 400, bw*4*1000000000, 400)
    kmin_map = "6 %d %d %d %d %d %d %d %d %d %d %d %d" % (bw*200000000, 100, bw*500000000, 100, bw*1000000000, 100, bw*2*1000000000, 100, bw*2500000000, 100, bw*4*1000000000, 100)
    pmax_map = "6 %d %d %d %d %d %.2f %d %.2f %d %.2f %d %.2f" % (bw*200000000, 0.2, bw*500000000, 0.2, bw*1000000000, 0.2, bw*2*1000000000, 0.2, bw*2500000000, 0.2, bw*4*1000000000, 0.2)

    qlen_mon_start = flowgen_start_time
    qlen_mon_end = flowgen_stop_time

    if (cc_mode == 1):
        ai = 10 * bw / 25
        hai = 25 * bw / 25
        dctcp_ai = 1000
        fast_react = 0
        mi = 0
        int_multi = 1
        ewma_gain = 0.00390625

        config = config_template.format(id=config_ID, topo=topo, flow=flow,
                                        qlen_mon_start=qlen_mon_start, qlen_mon_end=qlen_mon_end, flowgen_start_time=flowgen_start_time,
                                        flowgen_stop_time=flowgen_stop_time, sw_monitoring_interval=sw_monitoring_interval,
                                        load=netload, buffer_size=buffer, lb_mode=lb_mode, cwh_tx_expiry_time=cwh_tx_expiry_time,
                                        cwh_extra_reply_deadline=cwh_extra_reply_deadline, cwh_default_voq_waiting_time=cwh_default_voq_waiting_time,
                                        cwh_path_pause_time=cwh_path_pause_time, cwh_extra_voq_flush_time=cwh_extra_voq_flush_time,
                                        enabled_pfc=enabled_pfc, enabled_irn=enabled_irn, cc_mode=cc_mode, ai=ai, hai=hai, dctcp_ai=dctcp_ai,
                                        has_win=has_win, var_win=var_win, fast_react=fast_react, mi=mi, int_multi=int_multi, ewma_gain=ewma_gain,
                                        kmax_map=kmax_map, kmin_map=kmin_map, pmax_map=pmax_map)
    
    with open(config_name, "w") as file:
        file.write(config)

    # run program
    print("Running simulation...")
    output_log = config_name.replace(".txt", ".log")
    run_command = "./waf --run 'scratch/network-load-balance {config_name}' > {output_log} 2>&1".format(config_name=config_name, output_log=output_log)
    with open("./mix/.history", "a") as history:
        history.write(run_command + "\n")
        history.write("./waf --run 'scratch/network-load-balance' --command-template='gdb --args %s {config_name}'\n".format(config_name=config_name))
        history.write("\n")

    waf_ret = os.system("./waf --run 'scratch/network-load-balance {config_name}' > {output_log} 2>&1".format(config_name=config_name, output_log=output_log))
    if waf_ret != 0:
        print(f"WARNING: ./waf exited with code {waf_ret}. The simulation likely "
              f"crashed or asserted (e.g. a flow referenced a non-host node ID). "
              f"Check {output_log} before trusting the FCT/queue analysis below -- "
              f"it will still run on whatever partial output exists.")

    # Analyze FCT
    fct_analysis_time_limit_begin = int(flowgen_start_time * 1e9) + int(0.005 * 1e9)
    fct_analysistime_limit_end = int(flowgen_stop_time * 1e9) + int(0.05 * 1e9)

    print("Analyzing output FCT...")
    os.system("python3 fctAnalysis.py -id {config_ID} -dir {dir} -bdp {bdp} -sT {fct_analysis_time_limit_begin} -fT {fct_analysistime_limit_end} > /dev/null 2>&1".format(
        config_ID=config_ID, dir=os.getcwd(), bdp=bdp, fct_analysis_time_limit_begin=fct_analysis_time_limit_begin, fct_analysistime_limit_end=fct_analysistime_limit_end))

    if lb_mode == 9: 
        queue_analysis_time_limit_begin = int(flowgen_start_time * 1e9) + int(0.005 * 1e9)
        queue_analysistime_limit_end = int(flowgen_stop_time * 1e9)
        print("Analyzing output Queue...")
        os.system("python3 queueAnalysis.py -id {config_ID} -dir {dir} -sT {queue_analysis_time_limit_begin} -fT {queue_analysistime_limit_end} > /dev/null 2>&1".format(
            config_ID=config_ID, dir=os.getcwd(), queue_analysis_time_limit_begin=queue_analysis_time_limit_begin, queue_analysistime_limit_end=queue_analysistime_limit_end,
            monitoringInterval=sw_monitoring_interval))

    print("\n\n============== Done ============== ")

if __name__ == "__main__":
    main()