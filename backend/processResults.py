#!/usr/bin/python
import sys, os, re
import json
import argparse
import subprocess
from glob import glob
from pysam import AlignmentFile

"""
This code is part of the bulkPlasmidSeq distribution
(https://github.com/Boyle-Lab/bulkPlasmidSeq) and is governed by its license.
Please see the LICENSE file that should have been included as part of this
package. If not, see <https://www.gnu.org/licenses/>.

This program is free software: you can redistribute it and/or modify
it under the terms of the GNU General Public License as published by
the Free Software Foundation, either version 3 of the License, or
(at your option) any later version.

This program is distributed in the hope that it will be useful,
but WITHOUT ANY WARRANTY; without even the implied warranty of
MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
GNU General Public License for more details.

CONTACT: Adam Diehl, adadiehl@umich.edu
"""

nucs = ['a', 'c', 'g', 't', 'A', 'C', 'G', 'T']

nucColors = {
    'a': '<span class="aNuc">a</span>',
    'c': '<span class="cNuc">c</span>',
    'g': '<span class="gNuc">g</span>',
    't': '<span class="tNuc">t</span>',
    'A': '<span class="aNuc">A</span>',
    'C': '<span class="cNuc">C</span>',
    'G': '<span class="gNuc">G</span>',
    'T': '<span class="tNuc">T</span>',
    '.': '<span class="subst">.</span>',
    '-': '-',
    'N': 'N',
    'n': 'n'
}

def find_pipeline_output(consensus_path, name, suffix):
    """Return the path of the pipeline output file for reference `name`, named
    <name>_<n><suffix> (e.g. "<name>_0_consensus.fasta", "<name>_0.txt").
    Matches the name exactly: a glob on name + '*' also matched other references
    whose names start with this one, and broke on names containing [ ] * ?."""
    pattern = re.compile(re.escape(name) + r'_(\d+)' + re.escape(suffix) + '$')
    matches = []
    for fname in os.listdir(consensus_path):
        m = pattern.match(fname)
        if m:
            matches.append((int(m.group(1)), fname))
    if not matches:
        raise FileNotFoundError("No %s file found for reference %s in %s" %
                                (suffix, name, consensus_path))
    return os.path.join(consensus_path, min(matches)[1])

if __name__ == "__main__":
    # Intersect two sets of input intervals and return the result.
    parser = argparse.ArgumentParser(description='Python handle for medaka model list retrieval.')

    parser.add_argument(
        "fasta_path", type=str,
        help="Path to input reference fasta files."
    )
    parser.add_argument(
        "consensus_path", type=str,	
        help="Path to consensus fasta files. (Pairwise alignments are also in this directory.)"
    )
    parser.add_argument(
        "filtered_bam_file", type=str,
        help="Path to filtered alignment bam file."
    )
    
    args = parser.parse_args()


    # First process filtered bam file to get the sequencing coverage for each plasmid.
    seq_coverages = {}
    bam_f = AlignmentFile(args.filtered_bam_file, "rb")
    for read in bam_f.fetch():
        if read.reference_name in seq_coverages.keys():
            seq_coverages[read.reference_name] += 1
        else:
            seq_coverages[read.reference_name] = 1
            
    # Data will be stored in a dictionary that will be returned as a json string.
    ret = []
    
    # Input fasta files will be used to coordinate results gathering
    for fasta_file in glob(args.fasta_path + '/*'): # This only works because we know this directory only has input fastas!
        # Each record has a dictionary of associated values.
        res = {
            # "ok", or "no_reads" when no filtered reads aligned to this reference
            # (no consensus or pairwise alignment is produced for it).
            "status": "ok",
            "input_fasta_name": "",
            "input_fasta_seq": "",
            "sequencing_cov": 0,
            "consensus_name": "",
            "consensus_seq": "",
            "pairwise_algn_name": "",
            "pairwise_algn_seq": "",
            "pairwise_algn_stats": {
                "seq1_name": "",
                "seq2_name": "",
                "length" : 0,
                "identity_str": "",
                "identity_pct": 0,
                "similarity_str": "",
                "similarity_pct": 0,
                "gaps_str": "",
                "gaps_pct": 0,
                "gaps_count": 0,
                "mismatch_count": 0,
                "mismatch_pct": 0,
                "score": 0,
                "longest_err_run": 0
            },
            "quality_metrics": {}
        }
        
        #sys.stderr.write("%s\n" % fasta_file)
        fasta_fname = os.path.basename(fasta_file)
        fasta_fname_root = os.path.splitext(fasta_fname)[0]
        seqname = fasta_fname_root

        # Retrieve the fasta filename and squence.
        f = open(fasta_file, 'r')
        #res["input_fasta_name"] = fasta_fname
        res["input_fasta_seq"] = f.read()
        f.close()
        #sys.stderr.write("%s\n" % res["input_fasta_seq"])
        match = re.search('^>(\S+)', res["input_fasta_seq"])
        if match:
            res["input_fasta_name"] = match.group(1)
            seqname = match.group(1)
        else:
            res["input_fasta_name"] = fasta_fname

        # Store the precomputed sequencing coverage. A reference with no reads in the
        # filtered alignment has no entry in seq_coverages and no consensus/alignment
        # files: report it with zero coverage instead of failing the whole run.
        res["sequencing_cov"] = seq_coverages.get(seqname, 0)
        if res["sequencing_cov"] == 0:
            res["status"] = "no_reads"
            ret.append(res)
            continue

        # Get the consensus sequence filename and sequence.
        consensus_seq_fname = find_pipeline_output(args.consensus_path, fasta_fname_root, '_consensus.fasta')
        #sys.stderr.write("%s\n" % consensus_seq_fname)
        f = open(consensus_seq_fname, 'r')
        res["consensus_name"] = os.path.basename(consensus_seq_fname)
        res["consensus_seq"] = f.read()
        f.close()
        #sys.stderr.write("%s\n" % res["consensus_name"])
        #sys.stderr.write("%s\n" % res["consensus_seq"])

        # Process the pairwise alignment. We need the summary stats and the alignment string.
        pw_algn_seq_fname = find_pipeline_output(args.consensus_path, fasta_fname_root, '.txt')
        res["pairwise_algn_name"] = os.path.basename(pw_algn_seq_fname)
        #sys.stderr.write("%s\n" % pw_algn_seq_fname)

        # Since sequence names are truncated at 13 characters, creating possible ambiguity,
        # we will replace sequence line labels with "Seq 1" or "Seq 2", which are identified
        # in the header as to which sequence they correspond to. We need a way to track which
        # sequence line we're appending.
        whichSeq = 1
        # The next variable is used to determine the longest run of consecutive errors.
        longest_err_run = 0
        # Keep track of the overall number of runs of contiguous gap characters.
        gap_count = 0
        # Keep track of the last nucleotide we examined in each seq (this needs to be maintained across lines!)
        last_nuc = {
            1: "",
            2: ""
        }
        with open(pw_algn_seq_fname, 'r') as f:
            for line in f:
                line.strip('\n')
                if len(line) == 1:
                    continue
                fields = re.split("[\s()/]+", line)
                #sys.stderr.write("%s\n" % (fields))
                if re.search('^# 1:', line):
                    res["pairwise_algn_stats"]["seq1_name"] = fields[-2]
                    res["pairwise_algn_seq"] = res["pairwise_algn_seq"] + 'Seq 1: ' + fields[-2] + ' (reference)\n'
                    #sys.stderr.write("%s\n" % (res["pairwise_algn_stats"]["seq1_name"]))
                elif re.search('^# 2:', line):
                    res["pairwise_algn_stats"]["seq2_name"] = fields[-2]
                    res["pairwise_algn_seq"] = res["pairwise_algn_seq"] + 'Seq 2: ' + fields[-2] + ' (consensus)\n\n'
                    #sys.stderr.write("%s\n" % (res["pairwise_algn_stats"]["seq2_name"]))
                elif re.search('^# Length', line):
                    res["pairwise_algn_stats"]["length"] = int(fields[-2])
                    #sys.stderr.write("%s\n" % (res["pairwise_algn_stats"]["length"])) 
                elif re.search('^# Identity', line):
                    res["pairwise_algn_stats"]["identity_str"] = int(fields[-4])
                    res["pairwise_algn_stats"]["identity_pct"] = float(re.sub('[()%]', '', fields[-2]))
                    #sys.stderr.write("%s, %.1f\n" % (res["pairwise_algn_stats"]["identity_str"], res["pairwise_algn_stats"]["identity_pct"]))
                elif re.search('^# Similarity', line):
                    res["pairwise_algn_stats"]["similarity_str"] = int(fields[-4])
                    res["pairwise_algn_stats"]["similarity_pct"] = float(re.sub('[()%]', '', fields[-2]))
                    #sys.stderr.write("%s, %.1f\n" % (res["pairwise_algn_stats"]["similarity_str"], res["pairwise_algn_stats"]["similarity_pct"]))
                elif re.search('^# Gaps', line):
                    res["pairwise_algn_stats"]["gaps_str"] = int(fields[-4])
                    res["pairwise_algn_stats"]["gaps_pct"] = float(re.sub('[()%]', '', fields[-2]))
                    #sys.stderr.write("%s, %.1f\n" % (res["pairwise_algn_stats"]["gaps_str"], res["pairwise_algn_stats"]["gaps_pct"]))
                elif re.search('^# Score', line):
                    res["pairwise_algn_stats"]["score"] = fields[-2]
                    #sys.stderr.write("%s\n" % (res["pairwise_algn_stats"]["score"]))
                elif re.search('^#', line):
                    continue
                else:
                    if re.search('^\s+', line):  # Sequence match/mismatch/gap line
                        whichSeq = 2
                        matches = re.findall('\.', line)
                        if matches:
                            res["pairwise_algn_stats"]["mismatch_count"] += len(matches)
                        line = re.sub('\.', nucColors['.'], line)
                    else:
                        # Sequence line: "<name> <start> <sequence> <end>". Parse it explicitly
                        # rather than splitting on "( ) /", which picks the wrong field when the
                        # name contains those characters.
                        seq_line = re.match(r'^(\S+)(\s+\d+\s+)(\S+)(.*)$', line, re.DOTALL)
                        if not seq_line:
                            res["pairwise_algn_seq"] = res["pairwise_algn_seq"] + re.sub('\n', '<br/>', line)
                            continue
                        seq_label, seq_pos, seq_str, seq_rest = seq_line.groups()
                        # Replace the (truncated) sequence name with "Seq 1"/"Seq 2", padded to
                        # keep the columns aligned.
                        label = ("Seq " + str(whichSeq)).ljust(len(seq_label))
                        # Add color codes to sequence string and count stretches of mismatches/gaps
                        _line = ""
                        consecutive_errs = 0
                        for nuc in seq_str:
                            # Ambiguity codes (IUPAC, e.g. Y, R, h) are shown uncolored.
                            _line = _line + nucColors.get(nuc, nuc)
                            # Also check for runs of gaps and/or mismatches
                            if nuc in ['.', '-'] and last_nuc[whichSeq] in ['.', '-']:
                                consecutive_errs += 1
                            if nuc == '-' and last_nuc[whichSeq] != '-':
                                gap_count += 1
                                #sys.stderr.write("nuc: %s, last_nuc: %s, gap_count: %d\n" % (nuc, last_nuc[whichSeq], gap_count))
                            last_nuc[whichSeq] = nuc
                        line = label + seq_pos + _line + seq_rest
                        if consecutive_errs > longest_err_run:
                            longest_err_run = consecutive_errs
                        if whichSeq == 2:
                            line = line + '\n'
                            whichSeq = 1
                        line = re.sub('\n', '<br/>', line)
                    res["pairwise_algn_seq"] = res["pairwise_algn_seq"] + line
            #sys.stderr.write("%s" % res["pairwise_algn_seq"])
            #sys.stderr.write("%s\n" % res["pairwise_algn_stats"]["mismatch_count"])
            # Length is 0 when needle reports an empty alignment or the alignment file
            # has no "# Length" line (e.g. empty or truncated needle output).
            if res["pairwise_algn_stats"]["length"] > 0:
                res["pairwise_algn_stats"]["mismatch_pct"] = (res["pairwise_algn_stats"]["mismatch_count"] / res["pairwise_algn_stats"]["length"]) * 100
            res["pairwise_algn_stats"]["longest_err_run"] = longest_err_run
            res["pairwise_algn_stats"]["gaps_count"] = gap_count

        # Push the data to the return array
        ret.append(res)
        
    # Convert results to a json string and print to stdout
    ret_str = json.dumps(ret)
    sys.stdout.write("{}\n".format(ret_str))
