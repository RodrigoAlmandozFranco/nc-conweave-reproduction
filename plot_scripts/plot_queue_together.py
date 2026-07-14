"""
Plotting Queue Usage of results
This script improves upon the original by grouping Lossless and IRN RDMA
on the same plot to directly compare their memory footprints.
"""

#!/usr/bin/python3

import subprocess
import os
import sys
import argparse
import matplotlib as mpl
import matplotlib.pyplot as plt
import matplotlib.ticker as tick
import math
from cycler import cycler

# LB/CC mode matching
cc_modes = {
    1: "dcqcn",
    3: "hp",
    7: "timely",
    8: "dctcp",
}
lb_modes = {
    0: "fecmp",
    2: "drill",
    3: "conga",
    6: "letflow",
    9: "conweave",
}
# topologies mapped to their bandwidth-delay products
topo2bdp = {
    "leaf_spine_128_100G_OS2": 104000,  # 2-tier
    "fat_k4_100G_OS2": 156000, # 3-tier -> core 400G
    "fat_k8_100G_OS2": 156000,
}

def getFilePath():
    dir_path = os.path.dirname(os.path.realpath(__file__))
    print("File directory: {}".format(dir_path))
    return dir_path

def main():
    parser = argparse.ArgumentParser(description='Plotting Queue Usage of results')
    args = parser.parse_args()
    
    file_dir = getFilePath()
    fig_dir = file_dir + "/figures"
    output_dir = file_dir + "/../mix/output"
    history_filename = file_dir + "/../mix/.history"

    # make figures directory if it doesn't exist
    if not os.path.exists(fig_dir):
        os.makedirs(fig_dir)

    # read history file
    map_key_to_id = dict()

    with open(history_filename, "r") as f:
        for line in f.readlines():
            for topo in topo2bdp.keys():
                if topo in line:
                    parsed_line = line.replace("\n", "").split(',')
                    config_id = parsed_line[1]
                    cc_mode = cc_modes[int(parsed_line[2])]
                    lb_mode = lb_modes[int(parsed_line[3])]

                    # filter only for ConWeave
                    if lb_mode != "conweave":
                        continue

                    encoded_fc = (int(parsed_line[9]), int(parsed_line[10]))
                    if encoded_fc == (0, 1):
                        flow_control = "IRN"
                    elif encoded_fc == (1, 0):
                        flow_control = "Lossless"
                    else:
                        continue
                    
                    topo_val = parsed_line[13]
                    cdf = parsed_line[15]
                    netload = parsed_line[16]
                    
                    # group IRN and Lossless with the same Topo, Load, and CDF
                    key = (topo_val, netload, cdf)
                    
                    if key not in map_key_to_id:
                        map_key_to_id[key] = [[config_id, flow_control]]
                    else:
                        map_key_to_id[key].append([config_id, flow_control])

    # draw the plots
    for k, v in map_key_to_id.items():
        
        fig = plt.figure(figsize=(5, 3)) 
        ax = fig.add_subplot(111)
        ax.set_xlabel("Total Reorder Queue Size", fontsize=11.5)
        ax.set_ylabel("CDF", fontsize=11.5)
        
        for vv in v:
            config_id = vv[0]
            flow_control = vv[1] # "IRN" or "Lossless"
            
            filename_voq_volume = output_dir + "/{id}/{id}_out_voq_cdf.txt".format(id=config_id)
            data_voq_volume = {"x": [], "y": []}
            
            if not os.path.exists(filename_voq_volume):
                print("Warning: {} not found. Did queueAnalysis.py run for this config?".format(filename_voq_volume))
                continue
                
            # extract raw CDF data
            with open(filename_voq_volume, "r") as f:
                for line in f.readlines():
                    parsed_line = line.replace("\n","").split(" ")
                    data_voq_volume["x"].append(float(parsed_line[0]))
                    data_voq_volume["y"].append(float(parsed_line[3])) 

            line_style = '--' if flow_control == "Lossless" else '-'
            
            ax.plot(data_voq_volume["x"],
                    data_voq_volume["y"],
                    markersize=0,
                    linewidth=2.5,
                    color='black',
                    linestyle=line_style,
                    label="{} RDMA".format(flow_control))
            
        ax.legend(loc="lower right", borderaxespad=1,
            frameon=False, fontsize=11, facecolor='white')
        
        
        # format X-axis from Packets to Megabytes
        formatter = tick.FuncFormatter(lambda x, pos: f"{x/1000:g}MB")
        ax.xaxis.set_major_formatter(formatter)
        
        #  force custom Y-axis ticks
        ax.set_yticks([0.0, 0.25, 0.50, 0.75, 1.00])
        
        #  force X-axis to start at exactly 0 and end at 1MB (1,000,000 bytes)
        ax.set_xlim(0, 1000)
        
        #  force Y-axis to start at exactly 0, with a slight headroom for the 1.0 line
        ax.set_ylim(0, 1.05)
        
        fig.tight_layout()
        ax.grid(which='minor', alpha=0.2)
        ax.grid(which='major', alpha=0.5)
        
        fig_filename = fig_dir + "/{}.pdf".format("CDF_QUEUE_TOPO_{}_LOAD_{}_CDF_{}".format(k[0], k[1], k[2]))
        print(fig_filename)
        plt.savefig(fig_filename, transparent=False, bbox_inches='tight')
        plt.close()

if __name__=="__main__":
    main()