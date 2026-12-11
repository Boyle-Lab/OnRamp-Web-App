"""Regression tests for backend/processResults.py.

Run from the repository root with a Python that has pysam (e.g. the medaka env):
    python -m unittest discover -s backend/tests
"""
import json
import os
import subprocess
import sys
import tempfile
import unittest

try:
    import pysam
except ImportError:  # pragma: no cover
    pysam = None

SCRIPT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                      "processResults.py")

SEQ_A = "ACGT" * 25
SEQ_B = "TTGCA" * 20

PAIRWISE_A = """########################################
# 1: refA
# 2: refA_consensus
# Length: 12
# Identity:      11/12 (91.7%)
# Similarity:    11/12 (91.7%)
# Gaps:           0/12 ( 0.0%)
# Score: 50.0
########################################

refA               1 ACGTACGTACGT     12
                     |||||||||||.
refA_consens       1 ACGTACGTACGA     12

"""


def build_run(d):
    """Two references; only refA has reads, consensus and pairwise alignment."""
    ref = os.path.join(d, "refs")
    cons = os.path.join(d, "consensus_sequences")
    os.makedirs(ref)
    os.makedirs(cons)
    with open(os.path.join(ref, "refA.fasta"), "w") as f:
        f.write(">refA\n%s\n" % SEQ_A)
    with open(os.path.join(ref, "refB.fasta"), "w") as f:
        f.write(">refB\n%s\n" % SEQ_B)
    with open(os.path.join(cons, "refA_0_consensus.fasta"), "w") as f:
        f.write(">refA_0\n%s\n" % SEQ_A)
    with open(os.path.join(cons, "refA_0.txt"), "w") as f:
        f.write(PAIRWISE_A)

    header = {"HD": {"VN": "1.6", "SO": "coordinate"},
              "SQ": [{"SN": "refA", "LN": len(SEQ_A)},
                     {"SN": "refB", "LN": len(SEQ_B)}]}
    bam = os.path.join(d, "filtered_alignment.bam")
    with pysam.AlignmentFile(bam, "wb", header=header) as out:
        for i in range(5):
            a = pysam.AlignedSegment()
            a.query_name = "r%d" % i
            a.query_sequence = SEQ_A[:20]
            a.flag = 0
            a.reference_id = 0
            a.reference_start = i
            a.mapping_quality = 60
            a.cigar = ((0, 20),)
            a.query_qualities = pysam.qualitystring_to_array("I" * 20)
            out.write(a)
    pysam.index(bam)
    return ref, cons, bam


@unittest.skipIf(pysam is None, "pysam not installed")
class ZeroReadReferenceTest(unittest.TestCase):
    def test_zero_read_reference_does_not_fail_run(self):
        with tempfile.TemporaryDirectory() as d:
            ref, cons, bam = build_run(d)
            proc = subprocess.run([sys.executable, SCRIPT, ref, cons, bam],
                                  stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                  universal_newlines=True)
            self.assertEqual(proc.returncode, 0, proc.stderr)
            results = {r["input_fasta_name"]: r for r in json.loads(proc.stdout)}

        self.assertEqual(set(results), {"refA", "refB"})

        a = results["refA"]
        self.assertEqual(a["status"], "ok")
        self.assertEqual(a["sequencing_cov"], 5)
        self.assertEqual(a["consensus_name"], "refA_0_consensus.fasta")
        self.assertEqual(a["pairwise_algn_stats"]["length"], 12)
        self.assertEqual(a["pairwise_algn_stats"]["mismatch_count"], 1)

        b = results["refB"]
        self.assertEqual(b["status"], "no_reads")
        self.assertEqual(b["sequencing_cov"], 0)
        self.assertEqual(b["consensus_seq"], "")
        self.assertEqual(b["pairwise_algn_seq"], "")



def run_script(ref, cons, bam):
    proc = subprocess.run([sys.executable, SCRIPT, ref, cons, bam],
                          stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                          universal_newlines=True)
    return proc, ({r["input_fasta_name"]: r for r in json.loads(proc.stdout)}
                  if proc.returncode == 0 else None)


@unittest.skipIf(pysam is None, "pysam not installed")
class PairwiseAlignmentParsingTest(unittest.TestCase):
    def run_with_alignment(self, pairwise_txt):
        with tempfile.TemporaryDirectory() as d:
            ref, cons, bam = build_run(d)
            with open(os.path.join(cons, "refA_0.txt"), "w") as f:
                f.write(pairwise_txt)
            proc, results = run_script(ref, cons, bam)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        return results["refA"]

    def test_ambiguity_codes_in_alignment(self):
        # IUPAC codes (upper or lower case) used to raise KeyError: 'Y', 'h', ...
        a = self.run_with_alignment(PAIRWISE_A.replace(
            "refA               1 ACGTACGTACGT", "refA               1 ACGTACGTAYGh"))
        # Ambiguity codes are kept, uncolored.
        self.assertIn('</span>Y<span class="gNuc">G</span>h ', a["pairwise_algn_seq"])
        self.assertEqual(a["pairwise_algn_stats"]["mismatch_count"], 1)

    def test_sequence_name_with_parenthesis(self):
        # A "(" in the name used to shift the split fields (KeyError: '1').
        a = self.run_with_alignment(PAIRWISE_A.replace(
            "refA               1 ACGT", "re(A               1 ACGT"))
        self.assertNotIn("re(A", a["pairwise_algn_seq"])
        self.assertIn("Seq 1", a["pairwise_algn_seq"])

    def test_zero_length_alignment(self):
        # mismatch_count / length used to raise ZeroDivisionError.
        a = self.run_with_alignment(PAIRWISE_A.replace("# Length: 12", "# Length: 0"))
        self.assertEqual(a["pairwise_algn_stats"]["length"], 0)
        self.assertEqual(a["pairwise_algn_stats"]["mismatch_pct"], 0)

    def test_empty_alignment_file(self):
        # No "# Length" line at all (empty or truncated needle output).
        a = self.run_with_alignment("")
        self.assertEqual(a["pairwise_algn_stats"]["length"], 0)
        self.assertEqual(a["pairwise_algn_stats"]["mismatch_pct"], 0)
        self.assertEqual(a["pairwise_algn_seq"], "")



def build_named_run(d, names):
    """One reference per name, each with reads and pipeline output named the way
    the pipeline names it: <name>_0_consensus.fasta and <name>_0.txt. Each
    alignment gets a distinct length so tests can tell which file was used."""
    ref = os.path.join(d, "refs")
    cons = os.path.join(d, "consensus_sequences")
    os.makedirs(ref)
    os.makedirs(cons)
    lengths = {}
    for i, name in enumerate(names):
        lengths[name] = 100 + i
        with open(os.path.join(ref, name + ".fasta"), "w") as f:
            f.write(">%s\n%s\n" % (name, SEQ_A))
        with open(os.path.join(cons, name + "_0_consensus.fasta"), "w") as f:
            f.write(">%s_0\n%s\n" % (name, SEQ_A))
        with open(os.path.join(cons, name + "_0.txt"), "w") as f:
            f.write(PAIRWISE_A.replace("# Length: 12", "# Length: %d" % lengths[name]))

    header = {"HD": {"VN": "1.6", "SO": "coordinate"},
              "SQ": [{"SN": n, "LN": len(SEQ_A)} for n in names]}
    bam = os.path.join(d, "filtered_alignment.bam")
    with pysam.AlignmentFile(bam, "wb", header=header) as out:
        for ref_id in range(len(names)):
            for i in range(3):
                a = pysam.AlignedSegment()
                a.query_name = "r%d_%d" % (ref_id, i)
                a.query_sequence = SEQ_A[:20]
                a.flag = 0
                a.reference_id = ref_id
                a.reference_start = i
                a.mapping_quality = 60
                a.cigar = ((0, 20),)
                a.query_qualities = pysam.qualitystring_to_array("I" * 20)
                out.write(a)
    pysam.index(bam)
    return ref, cons, bam, lengths


@unittest.skipIf(pysam is None, "pysam not installed")
class OutputFileMatchingTest(unittest.TestCase):
    def check_names(self, names):
        with tempfile.TemporaryDirectory() as d:
            ref, cons, bam, lengths = build_named_run(d, names)
            proc, results = run_script(ref, cons, bam)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(set(results), set(names))
        for name in names:
            r = results[name]
            self.assertEqual(r["consensus_name"], name + "_0_consensus.fasta")
            self.assertEqual(r["pairwise_algn_name"], name + "_0.txt")
            self.assertEqual(r["pairwise_algn_stats"]["length"], lengths[name])

    def test_names_that_are_prefixes_of_each_other(self):
        # glob(name + "*") matched both, and [0] could return the other one's files.
        self.check_names(["pAB", "pAB304", "pAB3", "pXY1453", "pXY1453longerName"])

    def test_glob_special_characters_in_names(self):
        # "[...]" is a glob character class, so glob() found nothing (IndexError).
        self.check_names(["ref[NotMade]", "ref*1", "ref?2"])


if __name__ == "__main__":
    unittest.main()
