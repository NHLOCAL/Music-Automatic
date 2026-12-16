from difflib import SequenceMatcher
from random import Random

import pytest

from music_organizer.scripts.identify_similarities import (
    find_text_similarity,
    similarity_sure,
)


def test_similarity_matches_exhaustive_search():
    rng = Random(878)
    alphabet = " אבגדab12🎵"
    names = ["".join(rng.choices(alphabet, k=rng.randrange(1, 22))) for _ in range(90)]
    names.extend(["", "a" * 250, "a" * 249 + "b", "אב גד", "אב גד", "אב גה", "אב גו"])
    for query in names:
        candidates = [(name, SequenceMatcher(None, query, name).ratio()) for name in names if name != query]
        best, ratio = max(candidates, key=lambda row: row[1])
        assert find_text_similarity(query, names) == (best, ratio, None)
        for strict in (True, False):
            cutoff = 1.0 - len(query.replace(" ", "")) * (0.01 if strict else 0.02)
            expected = (True, best) if ratio >= cutoff else (False, None)
            assert similarity_sure(query, names, strict) == expected


@pytest.mark.parametrize("function", [find_text_similarity, similarity_sure])
def test_degenerate_inputs_keep_original_errors(function):
    with pytest.raises(ValueError):
        function("abc", [])
    with pytest.raises(IndexError):
        function("abc", ["abc", "abc"])
