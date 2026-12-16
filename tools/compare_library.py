"""Differential library benchmark. Run with both trees' Python dependencies.

    python tools/compare_library.py ../baseline --kind flac --albums 680
    python tools/compare_library.py ../baseline --kind mp3 --albums 680
    python tools/compare_library.py ../baseline --kind metadata --albums 540

The first two modes require ffmpeg. FLAC uses silent tracks, MP3 short tones.
Metadata mode isolates processing after the scanner returns. Each trial starts
a fresh interpreter per tree and measures two analyses on the same runner.
Only the generated inputs are shared. Sorting scanner results in both workers
fixes the order of directional features independently of thread completion.
Time excludes the initial import, fixture generation and output verification.
"""

import argparse
import hashlib
import json
import logging
import os
import random
import subprocess
import sys
import time
from pathlib import Path
from statistics import median
from tempfile import TemporaryDirectory


def albums(count):
    for i in range(count):
        rng = random.Random(i if i % 35 else i + 1)

        def word(rng=rng):
            return "".join(rng.choices("אבגדהוזחטיכלמנסעפצקרשת", k=rng.randint(4, 22)))

        yield i, rng, word(), word(), word


def create_audio(root, kind, count):
    from mutagen.easyid3 import EasyID3
    from mutagen.flac import FLAC

    ffmpeg = ["ffmpeg", "-v", "error", "-f", "lavfi", "-i"]
    if kind == "flac":
        templates = []
        for duration in range(60, 360, 15):
            sample = root.parent / f"{duration}.flac"
            subprocess.run([*ffmpeg, f"anullsrc=r=16000:cl=mono:d={duration}", str(sample)], check=True)
            templates.append(sample.read_bytes())
    else:
        # Whole MPEG-1 frames at 128 kb/s and 48 kHz, without an extra header.
        tone = subprocess.check_output([
            *ffmpeg, "sine=frequency=440:sample_rate=48000:duration=4", "-b:a", "128k",
            "-f", "mp3", "-id3v2_version", "0", "-write_xing", "0", "pipe:1",
        ])
        if len(tone) % 384:
            raise RuntimeError("Unexpected frame size")

    for i, rng, artist, album, word in albums(count):
        folder = root / f"{i}-{artist}" / album
        folder.mkdir(parents=True)
        for j in range(10):
            title = word()
            path = folder / f"{j:02} {title}.{kind}"
            if kind == "flac":
                path.write_bytes(rng.choice(templates))
                tags = FLAC(path)
            else:
                path.write_bytes(tone[:384 * rng.randint(10, 155)])
                tags = EasyID3()
            tags.update({
                "title": title, "album": album, "artist": artist, "albumartist": artist,
                "date": str(rng.randint(2000, 2020)), "genre": rng.choice(["rock", "jazz", "folk", "reggae"]),
                "tracknumber": str(j),
            })
            tags.save(path)


def metadata(count):
    from music_dup_lib.models import FileInfo, FolderInfo

    result = {}
    for i, rng, artist, album, word in albums(count):
        path = Path(f"Lib/{i}/{album}")
        tracks = []
        for j in range(10):
            title = word()
            name = f"{j:02} {title}.mp3"
            tracks.append(FileInfo(
                name, path / name, ".mp3", rng.random() * 17, str(rng.getrandbits(64)),
                rng.uniform(30, 420), rng.choice([128, 192, 320]), title, artist, album, artist,
                {"date": str(rng.randint(2000, 2020)), "genre": rng.choice(["rock", "jazz", "folk", "reggae"]),
                 "tracknumber": str(j)},
            ))
        result[path] = FolderInfo(
            path, album, artist, tracks, file_hashes_present=True, avg_bitrate=256.0,
            unique_artists={artist}, unique_albums={album}, hebrew_metadata_ratio=1.0,
            metadata_completeness_ratio=1.0,
        )
    return result


def measure(root, kind, count):
    sys.path.insert(0, str(Path.cwd() / "album_deduplicator"))
    from music_dup_lib.core.data_store import DataStore
    from music_dup_lib.core.folder_scanner import FolderScanner
    from music_dup_lib.external.ml_similarity_model import MLSimilarityModel
    from music_dup_lib.services.analysis_orchestrator import (
        AnalysisOptions,
        AnalysisOrchestrator,
    )

    logging.disable(logging.WARNING)
    if not MLSimilarityModel().model_loaded:
        raise RuntimeError("Missing local model")
    if kind == "metadata":
        folders = metadata(count)
        FolderScanner.scan_folders = lambda *_: folders
    else:
        scan = FolderScanner.scan_folders
        FolderScanner.scan_folders = lambda *args: dict(sorted(scan(*args).items()))

    with TemporaryDirectory() as work:
        store = DataStore(Path(work) / "music.json", Path(work) / "comparisons.pkl")
        runner = AnalysisOrchestrator(store)
        results = {}
        for state in ("cold", "repeat"):
            wall, cpu = time.perf_counter(), time.process_time()
            snapshot = runner.run(AnalysisOptions([root]))
            times = {"wall": time.perf_counter() - wall, "cpu": time.process_time() - cpu}
            if state == "cold" and sys.platform == "linux":
                import resource
                times["peak_MiB"] = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024
            if (snapshot.counts.folders != count or snapshot.counts.compared_pairs != count * (count - 1) // 2
                    or snapshot.warnings.ml_unavailable):
                raise RuntimeError(snapshot.counts)
            results[state] = {
                "digest": hashlib.sha256(repr(snapshot).encode()).hexdigest(),
                "retained": len(snapshot.pairs), "metrics": times,
            }
            del snapshot
        return results


def compare(args):
    with TemporaryDirectory() as directory:
        root = Path(directory) / "generated"
        if args.kind != "metadata":
            create_audio(root, args.kind, args.albums)
        env = dict(os.environ, PYTHONHASHSEED="0", OPENBLAS_NUM_THREADS="1", ALBUM_DEDUP_USER_DATA_DIR=directory)
        trees = [args.path.resolve(), Path(__file__).resolve().parents[1]]
        command = [sys.executable, str(Path(__file__).resolve()), str(root), "--worker",
                   "--kind", args.kind, "--albums", str(args.albums)]
        trials = [[], []]
        for trial in range(args.repeats):
            for index in (trial % 2, 1 - trial % 2):
                run = subprocess.check_output(command, cwd=trees[index], env=env)
                trials[index].append(json.loads(run))
            for state in ("cold", "repeat"):
                a, b = [runs[-1][state] for runs in trials]
                if a["digest"] != b["digest"]:
                    raise RuntimeError(f"Different {state} snapshots on trial {trial + 1}")
                print(f'{trial + 1} {state} identical, {a["retained"]} retained pairs', flush=True)
        for state in ("cold", "repeat"):
            for name in trials[0][0][state]["metrics"]:
                before, after = [median(r[state]["metrics"][name] for r in runs) for runs in trials]
                print(f"{state} {name:8} {before:.5f} -> {after:.5f} ({before / after:.2f}x)")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path", type=Path)
    parser.add_argument("--kind", choices=("flac", "mp3", "metadata"), default="flac")
    parser.add_argument("--albums", type=int, default=680)
    parser.add_argument("--repeats", type=int, default=3)
    parser.add_argument("--worker", action="store_true", help=argparse.SUPPRESS)
    options = parser.parse_args()
    if options.albums < 2 or options.repeats < 1:
        parser.error("Provide at least two albums and one repeat")
    if options.worker:
        print(json.dumps(measure(options.path, options.kind, options.albums)))
    else:
        compare(options)
