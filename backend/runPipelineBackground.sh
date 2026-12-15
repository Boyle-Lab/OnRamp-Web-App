#!/bin/bash

# Run the bulk plasmid sequencing pipeline in the background and return the PID.
# The last argument is the output directory (with trailing slash).
# All arguments are quoted: names may contain spaces and shell special characters.
#
# When the pipeline exits, successfully or not, delete the copies of the reads it
# leaves in the output directory: input_reads.fastq (all uploaded reads, always),
# trimmed_reads.fastq (--trim) and filtered_reads.fastq (--filter), each about as
# large as the uploaded reads; and medaka's calls_to_draft.bam (all read alignments,
# filtered by the pipeline into filtered_alignment.bam) with its index. Nothing
# uses them after the pipeline exits.
# The PID returned is the subshell's, so /checkJob reports "running" until the
# cleanup is done. The subshell's output is redirected so that it does not hold
# this script's stdout open: the server waits for that to close.
out_dir="${@: -1}"
(
    python3 -u /usr/local/bulkPlasmidSeq/bulkPlasmidSeq.py "$@"
    rm -f "${out_dir}input_reads.fastq" "${out_dir}trimmed_reads.fastq" "${out_dir}filtered_reads.fastq" \
          "${out_dir}calls_to_draft.bam" "${out_dir}calls_to_draft.bam.bai"
) 1>>"${out_dir}pipelineProcess.err" 2>>"${out_dir}pipelineProcess.err" </dev/null &
echo $!
exit
