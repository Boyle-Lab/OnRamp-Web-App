#!/bin/bash

# Run the tar command to prepare file for results download in the background and return the PID.
# Usage: runPrepareDownload.sh <output tarball> <results dir> <file>... <log dir>
# All arguments are quoted: names may contain spaces and shell special characters.
out_file="$1"
results_dir="$2"
shift 2
log_dir="${@: -1}"
files=("${@:1:$#-1}")
cd "$results_dir" || exit 1
tar -czf "$out_file" "${files[@]}" 1>"$log_dir/pipelineProcess.out" 2>"$log_dir/pipelineProcess.err" &
echo $!
exit
