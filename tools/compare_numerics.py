"""Check graph decisions, score dictionaries, ML columns and predictions exactly.

Run python tools/compare_numerics.py ../baseline with both trees' dependencies.
Workers share a hash seed but import only their own copy of the application.
"""

import argparse
import hashlib
import json
import logging
import os
import random
import subprocess
import sys
from itertools import combinations
from pathlib import Path
from tempfile import TemporaryDirectory


def check_graphs(rng):
    from music_dup_lib.services.dto import AlbumSummary, PairAnalysis
    from music_dup_lib.services.recommendation_service import RecommendationService

    digest = hashlib.sha256()
    for _ in range(1000):
        albums = {
            str(i): AlbumSummary(
                str(i),
                Path(str(i)),
                str(i),
                rng.choice([None, 55, 80, 90]),
                256,
                12,
                False,
                True,
                0.0,
                0.0,
                12.0,
            )
            for i in range(rng.randrange(2, 26))
        }
        pairs = {}
        for a, b in combinations(albums, 2):
            if rng.random() < 0.6:
                continue
            if rng.randrange(2):
                a, b = b, a
            key = f"{a}/{b}"
            score = rng.choice([60, 60.0001, 80, 90, 90.01, 100])
            pairs[key] = PairAnalysis(
                key,
                a,
                b,
                Path(a),
                Path(b),
                score,
                None,
                score,
                None,
                score,
                None,
                None,
                None,
                None,
                score == 100,
            )
        graph = RecommendationService().build_clusters({}, pairs, albums)
        digest.update(repr(graph).encode())
    return digest.hexdigest()


def make_folders(rng):
    from music_dup_lib.models import FileInfo, FolderInfo

    def word():
        return rng.choice([None, "", "  שלום ", "aD", "001", "🎵", "אמן", "hi "])

    for i in range(68):
        path = Path(f"root{i % 5}/name{i}")
        files = [
            FileInfo(
                f"{j} {word()}.mp3",
                path / str(j),
                ".mp3",
                rng.choice([0, 5, 4.75, 8]),
                rng.choice(["a", "b", "c", None]),
                rng.choice([None, 170, 174, 10, 0]),
                rng.choice([None, 0, 320]),
                word(),
                word(),
                word(),
                word(),
                {"genre": word(), "date": word(), "artist": word()},
            )
            for j in range(7)
        ]
        yield FolderInfo(
            path,
            path.name,
            path.parent.name,
            files,
            word(),
            [{"name": str(j), "size_bytes": rng.randrange(500), "hash": word()} for j in range(i % 4)],
            i % 3 != 0,
            160,
            {"x", str(i)},
            set(),
            rng.random(),
            rng.random(),
            quality_score=rng.choice([None, 0.0, 75.0]),
        )


def worker():
    sys.path.insert(0, str(Path.cwd() / "album_deduplicator"))
    from music_dup_lib.core.comparison_engine import ComparisonEngine
    from music_dup_lib.external.ml_similarity_model import MLSimilarityModel

    rng = random.Random(434)
    logging.disable(logging.WARNING)
    results = {"1000 recommendation graphs": check_graphs(rng)}
    model = MLSimilarityModel()
    if not model.model_loaded:
        raise RuntimeError("The bundled model must be available")
    folders = list(make_folders(rng))
    comparisons, features = hashlib.sha256(), hashlib.sha256()
    batch = []
    for enabled in (False, True):
        engine = ComparisonEngine(enabled)
        for a, b in combinations(folders, 2):
            result = engine.compare_two_folders(a, b)
            comparisons.update(repr(result).encode())
            vector = model._build_feature_vector(a, b, result)
            if vector is None or len(vector) != 106:
                raise RuntimeError(f"Invalid feature vector for {a.path} and {b.path}")
            features.update(repr(vector).encode())
            batch.append((a, b, result))
    scores = model.predict_similarities_for_pairs(batch)
    if len(scores) != len(batch) or None in scores:
        raise RuntimeError("Missing predictions")
    results[f"{len(batch)} comparisons"] = comparisons.hexdigest()
    results[f"{len(batch)} feature vectors"] = features.hexdigest()
    results[f"{len(scores)} predictions"] = hashlib.sha256(repr(scores).encode()).hexdigest()
    return results


def compare(baseline):
    script = Path(__file__).resolve()
    with TemporaryDirectory() as work:
        env = dict(os.environ, PYTHONHASHSEED="0", OPENBLAS_NUM_THREADS="1", ALBUM_DEDUP_USER_DATA_DIR=work)
        command = [sys.executable, str(script), "--worker"]
        reference, current = [
            json.loads(subprocess.check_output(command, cwd=tree, env=env))
            for tree in (baseline.resolve(), script.parents[1])
        ]
    for name, value in reference.items():
        if current.get(name) != value:
            raise RuntimeError(f"Different outputs for {name}")
        print(f"{name} identical ({value})")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("baseline", type=Path, nargs="?")
    parser.add_argument("--worker", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.worker:
        print(json.dumps(worker()))
    elif args.baseline:
        compare(args.baseline)
    else:
        parser.error("Pass a clean baseline checkout")
