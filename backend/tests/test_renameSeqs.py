"""Regression tests for backend/renameSeqs.py.

Run from the repository root:
    python -m unittest discover -s backend/tests
"""
import os
import subprocess
import sys
import tempfile
import unittest

SCRIPT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                      "renameSeqs.py")


def rename(file_name, contents):
    """Write one fasta file, run renameSeqs.py on its folder, return the new contents."""
    with tempfile.TemporaryDirectory() as d:
        path = os.path.join(d, file_name)
        with open(path, "w") as f:
            f.write(contents)
        proc = subprocess.run([sys.executable, SCRIPT, d],
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                              universal_newlines=True)
        if proc.returncode != 0:
            raise AssertionError(proc.stderr)
        with open(path) as f:
            return f.read()


class RenameSeqsTest(unittest.TestCase):
    def test_plain_header(self):
        self.assertEqual(rename("pAB1.fasta", ">seq1 some description\nACGT\nTTGA\n"),
                         ">pAB1 some description\nACGT\nTTGA\n")

    def test_regex_characters_in_header(self):
        # The header used to be the regex pattern: these crashed (re.error)
        # or silently kept their old name.
        cases = {
            ">*star seq\n": ">pAB1 seq\n",            # nothing to repeat
            ">pUC19(mod)  2686 bp\n": ">pAB1  2686 bp\n",  # not renamed
            ">x+y\n": ">pAB1\n",                      # not renamed
            ">ref[8-5]\n": ">pAB1\n",                 # bad character range
            ">C:\\Refs\\p1\n": ">pAB1\n",             # bad escape \R
            ">ab(c\n": ">pAB1\n",                     # missing )
        }
        for header, expected in cases.items():
            with self.subTest(header=header):
                self.assertEqual(rename("pAB1.fasta", header + "ACGT\n"), expected + "ACGT\n")

    def test_name_repeated_in_description_is_kept(self):
        # Only the name token is replaced, not other occurrences in the line.
        self.assertEqual(rename("pAB1.fasta", ">abc abc copy\nACGT\n"),
                         ">pAB1 abc copy\nACGT\n")

    def test_backslash_in_file_name(self):
        # The file name used to be a re.sub replacement string ("\\1" etc.).
        self.assertEqual(rename("p\\1x.fasta", ">old\nACGT\n"), ">p\\1x\nACGT\n")


if __name__ == "__main__":
    unittest.main()
