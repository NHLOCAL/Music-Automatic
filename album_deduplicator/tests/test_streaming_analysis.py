from pathlib import Path

from music_dup_lib import config
from music_dup_lib.core.comparison_engine import ComparisonEngine
from music_dup_lib.core.folder_scanner import FolderScanner
from music_dup_lib.external.ml_similarity_model import MLSimilarityModel
from music_dup_lib.models import FileInfo, FolderComparisonResult, FolderInfo
from music_dup_lib.services.analysis_orchestrator import (
    AnalysisOptions,
    AnalysisOrchestrator,
    DisplayProgress,
)


class Store:
    def __init__(self):
        self.cache = {}

    def load_comparison_results(self, **kwargs):
        return dict(self.cache)

    def save_comparison_results(self, rows, **kwargs):
        for row in rows:
            self.cache[frozenset((str(row.folder1_path), str(row.folder2_path)))] = row


def library(size):
    folders = {}
    for i in range(size):
        path = Path(str(i))
        files = [
            FileInfo(
                f"{j}.mp3", path / f"{j}.mp3", ".mp3", 3.0, file_hash=str(i // 2), title=str(i)
            )
            for j in range(3 + (i % 3 if i else 5))
        ]
        folders[path] = FolderInfo(path, path.name, "root", files=files, file_hashes_present=True)
    return folders


def install_model(monkeypatch, predict, batch_size=7):
    def init(self):
        self.model_loaded = True
        self.prediction_batch_size = batch_size

    monkeypatch.setattr(MLSimilarityModel, "__init__", init)
    monkeypatch.setattr(MLSimilarityModel, "predict_similarities_for_pairs", predict)


def test_stream_and_list_match_for_mixed_groups_and_cached_pairs(monkeypatch):
    folders = library(37)
    monkeypatch.setattr(FolderScanner, "scan_folders", lambda *_: folders)
    calls = []

    def predict(self, rows):
        calls.append([(left.path, right.path) for left, right, _ in rows])
        return [float(int(left.path.name) * 3) for left, _, _ in rows]

    install_model(monkeypatch, predict)

    def run(limit):
        calls.clear()
        monkeypatch.setattr(config, "ML_PREDICTION_BATCH_SIZE", limit)
        store = Store()
        store.save_comparison_results(
            [FolderComparisonResult(Path("4"), Path("1"), weighted_score=93)]
        )
        events = []
        snapshot = AnalysisOrchestrator(store).run(AnalysisOptions([Path(".")]), events.append)
        assert folders[Path("0")].quality_score is None
        return snapshot, store.cache, events, list(calls)

    assert run(5000) == run(7)


def test_first_prediction_runs_before_more_than_one_batch_is_allocated(monkeypatch):
    folders = library(35)
    monkeypatch.setattr(FolderScanner, "scan_folders", lambda *_: folders)
    original = ComparisonEngine.compare_two_folders
    computed = []
    observed = []

    def compare(self, *args):
        computed.append(1)
        return original(self, *args)

    def predict(self, rows):
        observed.append(len(computed))
        return [0.0] * len(rows)

    install_model(monkeypatch, predict)
    monkeypatch.setattr(ComparisonEngine, "compare_two_folders", compare)
    snapshot = AnalysisOrchestrator(Store()).run(AnalysisOptions([]))
    assert observed[0] == 7
    assert len(computed) == snapshot.counts.compared_pairs
    assert len(computed) > 7


def test_display_progress_keeps_stage_boundaries_and_last_pair(monkeypatch):
    folders = library(140)
    monkeypatch.setattr(FolderScanner, "scan_folders", lambda *_: folders)
    install_model(monkeypatch, lambda self, rows: [0.0] * len(rows))
    events = []
    snapshot = AnalysisOrchestrator(Store()).run(
        AnalysisOptions([]), DisplayProgress(events.append)
    )
    assert list(dict.fromkeys(e.step for e in events)) == [
        "setup",
        "scan",
        "matching",
        "quality",
        "scoring",
        "complete",
    ]
    for step in ("matching", "scoring"):
        samples = [e.current for e in events if e.step == step]
        assert samples == sorted(set(samples))
        assert samples[-1] == snapshot.counts.compared_pairs
        assert len(samples) < snapshot.counts.compared_pairs


def test_repeated_scan_skips_only_proven_rejections_and_reuses_current_cache(monkeypatch):
    folders = library(37)
    monkeypatch.setattr(FolderScanner, "scan_folders", lambda *_: folders)
    calls = []

    def predict(self, rows):
        calls.extend(rows)
        return [100.0 if int(a.path.name) in (1, 2, 3) else 0.0 for a, b, _ in rows]

    install_model(monkeypatch, predict)
    monkeypatch.setattr(MLSimilarityModel, "model_digest", b"first", raising=False)
    store = Store()
    runner = AnalysisOrchestrator(store)
    initial = runner.run(AnalysisOptions([]))
    assert 0 < len(initial.pairs) <= len(store.cache) < initial.counts.compared_pairs // 4
    first = next(iter(store.cache.values()))
    first.weighted_score = 1.0
    first.ml_similarity_score = 0.0
    calls.clear()
    events = []
    actual = runner.run(AnalysisOptions([]), events.append)
    assert not calls
    expected_events = []
    expected = AnalysisOrchestrator(store).run(AnalysisOptions([]), expected_events.append)
    assert calls
    assert (actual, events) == (expected, expected_events)


def test_repeat_invalidated_by_inputs_order_model_options_and_cache_removal(monkeypatch):
    folders = library(37)
    monkeypatch.setattr(FolderScanner, "scan_folders", lambda *_: folders)
    calls = []

    def predict(self, rows):
        calls.extend(rows)
        return [100.0 if a.path.name == "1" else 0.0 for a, b, _ in rows]

    install_model(monkeypatch, predict)
    monkeypatch.setattr(MLSimilarityModel, "model_digest", b"first", raising=False)
    store = Store()
    runner = AnalysisOrchestrator(store)

    def verify(**kwargs):
        calls.clear()
        runner.run(AnalysisOptions([], **kwargs))
        assert calls

    verify()
    folders[Path("5")].files[0].all_tags["date"] = "1999"
    verify()
    folders = dict(reversed(list(folders.items())))
    verify()
    monkeypatch.setattr(MLSimilarityModel, "model_digest", b"second")
    verify()
    verify(bitrate_mode="high")
    verify(full_hash_scan=True)
    verify()
    store.cache.popitem()
    verify()
    verify(force_rescan=True)
    verify()
    verify(gemini_enabled=True)


def test_prediction_failure_does_not_certify_rejections(monkeypatch):
    folders = library(37)
    monkeypatch.setattr(FolderScanner, "scan_folders", lambda *_: folders)
    calls = []

    def predict(self, rows):
        scores = [0.0] * len(rows)
        if not calls:
            scores[0] = None
        calls.append(len(rows))
        return scores

    install_model(monkeypatch, predict)
    monkeypatch.setattr(MLSimilarityModel, "model_digest", b"first", raising=False)
    runner = AnalysisOrchestrator(Store())
    runner.run(AnalysisOptions([]))
    previous = len(calls)
    runner.run(AnalysisOptions([]))
    assert len(calls) > previous
    previous = len(calls)
    runner.run(AnalysisOptions([]))
    assert len(calls) == previous


def test_replay_checks_current_scores_and_keeps_cache_repairs(monkeypatch):
    folders = library(37)
    monkeypatch.setattr(FolderScanner, "scan_folders", lambda *_: folders)
    install_model(monkeypatch, lambda self, rows: [0.0] * len(rows))
    monkeypatch.setattr(MLSimilarityModel, "model_digest", b"first", raising=False)
    store = Store()
    # All three entries are initially too weak for review but must be saved.
    for i, j in [(1, 4), (1, 7), (1, 10)]:
        row = FolderComparisonResult(Path(str(i)), Path(str(j)), {}, 50.0, ml_similarity_score=50.0)
        store.cache[frozenset((str(i), str(j)))] = row
    runner = AnalysisOrchestrator(store)
    runner.run(AnalysisOptions([]))
    store.cache[frozenset(("1", "4"))].ml_similarity_score = 99.0
    reverse = store.cache[frozenset(("1", "7"))]
    reverse.folder1_path, reverse.folder2_path = reverse.folder2_path, reverse.folder1_path
    captured = []
    original = ComparisonEngine._clone_cached_result

    def trace(self, previous, first, second):
        captured.append((first, second))
        return original(self, previous, first, second)

    monkeypatch.setattr(ComparisonEngine, "_clone_cached_result", trace)
    result = runner.run(AnalysisOptions([]))
    assert (Path("1"), Path("10")) not in captured
    assert (Path("1"), Path("4")) in captured
    assert store.cache[frozenset(("1", "7"))].folder1_path == Path("1")
    assert result == AnalysisOrchestrator(store).run(AnalysisOptions([]))


def test_compact_replay_checks_bytes_including_scores_and_does_not_replace_full_cache(monkeypatch, tmp_path):
    import os
    import pickletools
    import struct

    from music_dup_lib.core.data_store import DataStore

    folders = {}
    for i in range(120):
        path = Path(str(i))
        files = [FileInfo("f", path / "f", ".flac", 1.0)]
        folders[path] = FolderInfo(path, path.name, "root", files=files)
    monkeypatch.setattr(FolderScanner, "scan_folders", lambda *_: folders)
    monkeypatch.setattr(
        ComparisonEngine, "compare_two_folders", lambda self, a, b: FolderComparisonResult(a.path, b.path)
    )
    install_model(monkeypatch, lambda self, rows: [
        100.0 if a.path.name == "0" else 50.0 if int(a.path.name) < 10 else 0.0
        for a, b, _ in rows
    ])
    monkeypatch.setattr(MLSimilarityModel, "model_digest", b"first", raising=False)
    path = tmp_path / "pairs.pkl"
    store = DataStore(tmp_path / "folders.json", path)
    runner = AnalysisOrchestrator(store)
    initial = runner.run(AnalysisOptions([]))
    assert len(initial.pairs) == 119
    assert len(runner._completed_scan.review_rows) == 119
    full = store.load_comparison_results()
    assert len(full) == 1145
    with monkeypatch.context() as m:
        def unexpected(*args, **kwargs):
            raise AssertionError("an unchanged, verified file should not be unpacked or rewritten")
        m.setattr(store, "load_comparison_results", unexpected)
        m.setattr(store, "save_comparison_results", unexpected)
        assert runner.run(AnalysisOptions([])) == initial
        assert runner.run(AnalysisOptions([])) == initial

    # Change one cached score while preserving the original timestamp and size.
    before = path.stat()
    payload = bytearray(path.read_bytes())
    pos = next(p for op, value, p in pickletools.genops(bytes(payload)) if op.name == "BINFLOAT" and value == 50.0)
    struct.pack_into(">d", payload, pos + 1, 100.0)
    path.write_bytes(payload)
    full[frozenset(("1", "2"))].ml_similarity_score = 100.0
    os.utime(path, ns=(before.st_atime_ns, before.st_mtime_ns))
    assert path.stat().st_size == before.st_size
    actual = runner.run(AnalysisOptions([]))
    assert len(actual.pairs) == 120
    assert actual == AnalysisOrchestrator(store).run(AnalysisOptions([]))
    assert store.load_comparison_results() == full
