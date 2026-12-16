import hashlib
from pathlib import Path
from unittest.mock import patch

from music_dup_lib.core.data_store import DataStore
from music_dup_lib.core.file_processor import FileProcessor
from music_dup_lib.core.folder_scanner import FolderScanner
from music_dup_lib.models import FileInfo, FolderInfo
from music_dup_lib.services.analysis_orchestrator import (
    AnalysisOptions,
    AnalysisOrchestrator,
)
from music_dup_lib.services.dto import AlbumCluster, AnalysisSnapshot
from music_dup_lib.services.user_decision_store import UserDecisionStore


def test_decision_batch_preserves_unrelated_records_and_normalizes_selections(tmp_path):
    disk = UserDecisionStore(tmp_path / "decisions.json")
    snapshot = AnalysisSnapshot()
    for name in "abcd":
        snapshot.clusters[name] = AlbumCluster(
            name, ["keep", "drop"], [], "keep", "review", [], [], ["drop"], ""
        )
    disk.save_changes(snapshot, {"a": "keep", "b": "keep"}, {})
    with patch.object(disk, "_write_data_unlocked", wraps=disk._write_data_unlocked) as write:
        disk.save_changes(
            snapshot,
            {"b": None, "c": "keep", "d": "keep", "unknown": "keep"},
            {"c": {"keep", "drop", "unrelated"}},
        )
        write.assert_called_once()
    restored = disk.decisions_for_snapshot(snapshot)
    assert set(restored) == {"a", "c", "d"}
    assert restored["c"].delete_folder_ids == {"drop"}
    assert restored["d"].delete_folder_ids == set()


def test_full_hash_matches_sha256_across_buffer_boundaries(tmp_path):
    processor = FileProcessor(full_hash_scan=True)
    file = tmp_path / "track.wav"
    for size in (0, 1, 262143, 262144, 262145, 1048591):
        content = (bytes(range(256)) * (size // 256 + 1))[:size]
        file.write_bytes(content)
        assert processor._calculate_full_hash(file) == hashlib.sha256(content).hexdigest()


def test_unchanged_comparisons_are_not_rewritten(tmp_path, monkeypatch):
    folders = {}
    for key in ("first", "second"):
        path = Path(key)
        track = FileInfo("song.mp3", path / "song.mp3", ".mp3", 1.0, file_hash="same")
        folders[path] = FolderInfo(path, key, "root", files=[track], file_hashes_present=True)
    monkeypatch.setattr(FolderScanner, "scan_folders", lambda self, roots: folders)
    disk = DataStore(tmp_path / "music.json", tmp_path / "pairs.pkl")
    orchestrator = AnalysisOrchestrator(disk)
    options = AnalysisOptions([tmp_path])
    with patch.object(disk, "save_comparison_results", wraps=disk.save_comparison_results) as save:
        initial = orchestrator.run(options)
        warm = orchestrator.run(options)
        save.assert_called_once()
        assert initial.clusters == warm.clusters
        assert initial.pairs.keys() == warm.pairs.keys()
        # Pair direction is observable and must be persisted when it changes.
        folders = dict(reversed(list(folders.items())))
        orchestrator.run(options)
        assert save.call_count == 2


def test_forced_scan_without_hits_replaces_stale_hash_matches(tmp_path, monkeypatch):
    from music_dup_lib import config
    from music_dup_lib.core.comparison_engine import ComparisonEngine
    from music_dup_lib.external.ml_similarity_model import MLSimilarityModel
    from music_dup_lib.models import FolderComparisonResult

    store = DataStore(tmp_path / "folders.json", tmp_path / "pairs.pkl")
    runner = AnalysisOrchestrator(store)
    paths = [tmp_path / "A", tmp_path / "B"]
    folders = {p: FolderInfo(p, p.name, "root", files=[FileInfo("f", p / "f", ".mp3", 1.0,
               file_hash="same")], file_hashes_present=True) for p in paths}
    monkeypatch.setattr(FolderScanner, "scan_folders", lambda *_: folders)
    assert runner.run(AnalysisOptions([tmp_path])).pairs
    folders[paths[1]].files[0].file_hash = "different"
    monkeypatch.setattr(ComparisonEngine, "compare_two_folders", lambda *_: FolderComparisonResult(*paths))
    monkeypatch.setattr(MLSimilarityModel, "predict_similarities_for_pairs", lambda *_: [0.0])
    assert not runner.run(AnalysisOptions([tmp_path], force_rescan=True)).pairs
    assert not runner.run(AnalysisOptions([tmp_path])).pairs

    unrelated = tmp_path / "other.pkl"
    unrelated.write_bytes(b"untouched")
    monkeypatch.setattr(config, "COMPARISON_RESULTS_CACHE_FILE", unrelated)
    store.save_comparison_results([FolderComparisonResult(*paths, is_identical_by_hash=True)])
    runner.run(AnalysisOptions([tmp_path], clear_cache=True))
    assert unrelated.read_bytes() == b"untouched"
    assert not store.load_comparison_results()
