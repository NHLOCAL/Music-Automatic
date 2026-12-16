"""Run from the repository root with Python 3.10+ and all three modules' dependencies.

python tools/compare_performance.py /path/to/clean/baseline

Both trees run in fresh processes on the same generated WAV paths. The
comparison fails on any changed snapshot, preview or restored decision.
No music library, user decisions or project caches are read or modified.
"""

import argparse
import hashlib
import json
import logging
import os
import random
import subprocess
import sys
import wave
from pathlib import Path
from statistics import median
from tempfile import TemporaryDirectory
from time import perf_counter


def create_audio(root):
    for i in range(220):
        seed = i if i % 10 else i + 1
        folder = root / f"אלבום {i:04}"
        folder.mkdir(parents=True)
        for j in range(6):
            with wave.open(str(folder / f"{j} song {seed}.wav"), "wb") as track:
                track.setparams((1, 2, 8000, 0, "NONE", "NONE"))
                track.writeframes(random.Random(seed * 10 + j).randbytes(18000 + seed * 2))


def timed(results, name, function):
    start = perf_counter()
    value = function()
    elapsed = perf_counter() - start
    digest = hashlib.sha256(repr(value).encode()).hexdigest()
    results[name] = elapsed, digest


def measure(root, mode):
    sys.path[:0] = [str(Path.cwd() / part) for part in ("album_deduplicator", "music_organizer/scripts")]
    from music_dup_lib.core.data_store import DataStore
    from music_dup_lib.core.folder_scanner import FolderScanner
    from music_dup_lib.external.ml_similarity_model import MLSimilarityModel
    from music_dup_lib.services.analysis_orchestrator import (
        AnalysisOptions,
        AnalysisOrchestrator,
    )

    results = {}
    logging.disable(logging.WARNING)
    if mode == "components":
        components(results)
        return results

    if not MLSimilarityModel().model_loaded:
        raise RuntimeError("The bundled model must load for this benchmark")
    # Thread completion order otherwise changes asymmetric ML inputs.
    scan = FolderScanner.scan_folders
    FolderScanner.scan_folders = lambda *args: dict(sorted(scan(*args).items()))
    with TemporaryDirectory() as directory:
        store = DataStore(Path(directory) / "music.json", Path(directory) / "pairs.pkl")
        options = AnalysisOptions([root], full_hash_scan=mode == "full", disable_hash=mode == "off")

        def analyze():
            snapshot = AnalysisOrchestrator(store).run(options)
            if snapshot.counts.compared_pairs != 24090 or snapshot.warnings.ml_unavailable:
                raise RuntimeError(snapshot.counts)
            return snapshot

        for state in ("cold", "warm"):
            timed(results, mode + "-" + state, analyze)
    return results


def components(results):
    from api.session_store import SessionStore
    from identify_similarities import similarity_sure
    from music_dup_lib.services.analysis_orchestrator import AnalysisOptions
    from music_dup_lib.services.dto import AlbumCluster, AlbumSummary, PairAnalysis
    from music_dup_lib.services.recommendation_service import RecommendationService
    from music_dup_lib.services.user_decision_store import UserDecisionStore

    def album(key):
        return AlbumSummary(key, Path(key), key, 80, 256, 12, False, True, 0.0, 0.0, 12.0)

    albums = {str(i): album(str(i)) for i in range(5000)}
    pairs = {
        str(i): PairAnalysis(
            str(i),
            str(i),
            str(i + 1),
            Path(str(i)),
            Path(str(i + 1)),
            75,
            None,
            75,
            None,
            75,
            None,
            None,
            None,
            None,
            False,
        )
        for i in range(4999)
    }
    timed(results, "sparse-cluster", lambda: RecommendationService().build_clusters({}, pairs, albums))

    rng = random.Random(44)
    names = ["".join(rng.choices("אבגדהוזחטיכלמנסעפצקרשת ", k=rng.randrange(6, 19))) for _ in range(500)]
    names.extend([name[:-1] + "י" for name in names[:30]])
    timed(results, "artists", lambda: [similarity_sure(n, names, False) for n in names])

    with TemporaryDirectory() as directory:
        decisions = {}
        disk = UserDecisionStore(Path(directory) / "decisions.json")
        store = SessionStore(disk)
        session = store.create_session(AnalysisOptions([]))
        for i in range(500):
            c, a, b = f"c{i}", f"a{i}", f"b{i}"
            session.snapshot.albums.update({a: album(a), b: album(b)})
            session.snapshot.clusters[c] = AlbumCluster(c, [a, b], [], a, "review", [], [], [b], "")
            decisions[c] = a
        timed(results, "save-500", lambda: store.apply_decisions(session.session_id, decisions))
        timed(results, "restore-500", lambda: disk.decisions_for_snapshot(session.snapshot))


def compare(baseline, repeats):
    times = {}
    with TemporaryDirectory() as directory:
        root = Path(directory) / "audio"
        create_audio(root)
        trees = [baseline.resolve(), Path(__file__).resolve().parents[1]]
        env = dict(
            os.environ, PYTHONHASHSEED="0", OPENBLAS_NUM_THREADS="1", ALBUM_DEDUP_USER_DATA_DIR=directory
        )
        for mode in ("partial", "full", "off", "components"):
            for trial in range(repeats):
                runs = [None, None]
                for index in (trial % 2, 1 - trial % 2):
                    command = [sys.executable, str(Path(__file__).resolve()), "--worker", mode, str(root)]
                    runs[index] = json.loads(subprocess.check_output(command, cwd=trees[index], env=env))
                if runs[0].keys() != runs[1].keys():
                    raise RuntimeError("Missing benchmark results")
                for name, (elapsed, digest) in runs[0].items():
                    if digest != runs[1][name][1]:
                        raise RuntimeError(f"Different outputs for {name} on run {trial + 1}")
                    old, new = times.setdefault(name, ([], []))
                    old.append(elapsed)
                    new.append(runs[1][name][0])
            for name in runs[0]:
                before, after = map(median, times[name])
                print(
                    f"{name:18} {before:.5f}s -> {after:.5f}s  {before / after:.2f}x  identical", flush=True
                )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path", type=Path)
    parser.add_argument("--repeats", type=int, default=3)
    parser.add_argument("--worker", help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.worker:
        print(json.dumps(measure(args.path, args.worker)))
    elif args.repeats > 0:
        compare(args.path, args.repeats)
    else:
        parser.error("--repeats must be positive")
