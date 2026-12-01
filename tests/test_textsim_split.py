"""Sentence boundaries retain their semantics without retrying whitespace suffixes."""

import re
import subprocess
import sys

import pytest

from memory_tidy.textsim import _SENT_SPLIT, split_sentences

OLD_SPLIT = re.compile(r"(?<=[.!?])\s+(?=[\w\"'(`*\[])|;\s+|\s+[—–]\s+|\s+->\s+|\s+→\s+")


@pytest.mark.parametrize("text", [
    "First sentence. Second! 'Third?' [Fourth]",
    "Keep  these\tspaces untouched; then continue",
    "First — next – third -> fourth → fifth",
    "No->split or→split;nosplit.  /not-a-sentence",
    "Alpha\u2003\u2003—\t Beta.\tGamma",
    "Alpha   --   Beta   ->nosplit   →   Gamma",
    "First.   ! Second?  (Third)",
])
def test_ordinary_split_matches_previous_behavior(text):
    assert _SENT_SPLIT.split(text) == OLD_SPLIT.split(text)


def test_whitespace_and_line_numbers_are_preserved():
    assert split_sentences("# First. Second\n\nKeep  these\tspaces — Next") == [
        (1, "First."), (1, "Second"), (3, "Keep  these\tspaces"), (3, "Next")]


def test_long_whitespace_remains_complete_and_finishes():
    # A subprocess timeout bounds the regression without flaky microsecond thresholds.
    code = '''
from memory_tidy.textsim import split_sentences
for whitespace in (" " * 65536, "\\t" * 65536, "\\u2003" * 65536):
    assert split_sentences("Alpha" + whitespace + "Beta") == [(1, "Alpha" + whitespace + "Beta")]
    assert split_sentences("Alpha" + whitespace + "->" + whitespace + "Beta") == [(1, "Alpha"), (1, "Beta")]
    assert split_sentences("Alpha." + whitespace + "Beta") == [(1, "Alpha."), (1, "Beta")]
'''
    subprocess.run([sys.executable, "-c", code], check=True, timeout=5)
