#!/bin/bash

cecho(){  # source: https://stackoverflow.com/a/53463162/2886168
    RED="\033[0;31m"
    GREEN="\033[0;32m"
    YELLOW="\033[0;33m"
    NC="\033[0m" # No Color
    printf "${!1}${2} ${NC}\n"
}

cecho "GREEN" "Running AI Workload Simulations"

TOPOLOGY="leaf_spine_128_100G_OS2"
SIMUL_TIME="1.7"

cecho "YELLOW" "\n----------------------------------"
cecho "YELLOW" "TOPOLOGY: ${TOPOLOGY}"
cecho "YELLOW" "SIMUL_TIME floor: ${SIMUL_TIME}"
cecho "YELLOW" "----------------------------------\n"


python3 sweep_ai_flowsize.py --lbs fecmp letflow conga conweave --pfc 1 --irn 0 --topo ${TOPOLOGY} \
    --simul_time ${SIMUL_TIME} --sizes 524288 1048576 2097152 4194304 --out sweep_results_lossless.csv
    
  
python3 sweep_ai_flowsize.py --lbs fecmp letflow conga conweave --pfc 0 --irn 1 --topo ${TOPOLOGY} \
    --simul_time ${SIMUL_TIME} --sizes 524288 1048576 2097152 4194304 --out sweep_results_irn.csv
