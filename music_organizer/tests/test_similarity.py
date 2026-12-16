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


def test_bound_shortlist_never_drops_self_duplicates_ties_or_nonoptimal_lcs():
    # More exact matches than the shortlist can hold.
    query = "a" * 204
    names = [query] * 15 + [query + "x", query + "y", "ab"]
    assert find_text_similarity(query, names)[0] == query + "x"
    assert similarity_sure(query, names) == (True, query + "x")
    # Autojunk suppresses repeated characters on one side, even if LCS
    # gives a very high upper bound.
    names = ["b" + query] * 15 + [query[:190], "abc"]
    assert find_text_similarity(query, names)[0] == query[:190]
    assert similarity_sure(query, names) == (True, query[:190])


def test_merge_uses_initial_membership_but_rechecks_actual_paths(tmp_path, monkeypatch):
    from music_organizer.scripts.folder_merger import SingerMerger

    root = tmp_path / "music"
    root.mkdir()
    for name in ("source", "merged", "other"):
        (root / name).mkdir()
    (root / "source" / "song").write_text("track")
    (root / "other" / "keep").write_text("unchanged")
    csv = tmp_path / "artists.csv"
    csv.write_text("missing,merged\nother,missing\nsource,merged\nsource,other\nother,other\n")
    merger = SingerMerger(root, csv)
    monkeypatch.chdir(tmp_path)
    merger.merge_folders_by_csv()
    assert sorted(p.name for p in root.iterdir()) == ["merged", "other"]
    assert (root / "merged" / "song").read_text() == "track"
    assert (root / "other" / "keep").read_text() == "unchanged"
