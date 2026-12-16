from pathlib import Path
from types import SimpleNamespace

from music_dup_lib.services.dto import (
    AnalysisSnapshot,
    DeleteExecution,
    DeleteExecutionItem,
    DeletePreviewItem,
)
from music_dup_lib.services.user_feedback_logger import UserFeedbackLogger


def test_feedback_preserves_order_duplicates_fallback_and_changes_of_keeper(tmp_path, monkeypatch):
    snapshot = AnalysisSnapshot()
    targets = {"a": "k", "b": "k", "x": "k", "c": "q", "d": "k", "failed": "k"}
    ids = ["ka", "missing", "ak", "ka", "kb", "cq", "kd"]
    snapshot.clusters["c"] = SimpleNamespace(pair_ids=ids)
    snapshot.pairs = {
        pid: SimpleNamespace(folder1_id=pid[0], folder2_id=pid[1])
        for pid in ids if pid != "missing"
    }
    preview = [
        DeletePreviewItem(name, Path(name), name, keeper, keeper, Path(keeper), "c")
        for name, keeper in targets.items()
    ]
    execution = DeleteExecution(5, 1, results=[
        DeleteExecutionItem(name, Path(name), name != "failed", "event") for name in targets
    ])
    log = UserFeedbackLogger(tmp_path / "events.jsonl")
    events, lookups = [], []
    original = log._pairs_for_keeper

    def observe(*args):
        lookups.append(args[-1])
        return original(*args)

    monkeypatch.setattr(log, "_pairs_for_keeper", observe)
    monkeypatch.setattr(log, "_cluster_payload", lambda *_: {})
    monkeypatch.setattr(log, "_pair_payloads", lambda _, values: list(values))
    monkeypatch.setattr(log, "_append_event", events.append)
    log.log_delete_execution(session_id="test", snapshot=snapshot, execution=execution,
                             preview_items=preview, source="bulk_delete")
    assert lookups == ["k", "q", "k"]
    assert [event["pairs"] for event in events] == [["ka", "ak", "ka"], ["kb"], ids, ["cq"], ["kd"]]
