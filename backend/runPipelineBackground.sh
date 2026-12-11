#!/bin/bash

# Run the bulk plasmid sequencing pipeline in the background and return the PID.
# The last argument is the output directory (with trailing slash).
# All arguments are quoted: names may contain spaces and shell special characters.
out_dir="${@: -1}"
python3 -u /usr/local/bulkPlasmidSeq/bulkPlasmidSeq.py "$@" 1>>"${out_dir}pipelineProcess.err" 2>>"${out_dir}pipelineProcess.err"  &
echo $!
exit
