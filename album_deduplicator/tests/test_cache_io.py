import json
import pickle
from dataclasses import fields
from pathlib import Path

from mutagen.flac import FLAC, Picture, StreamInfo
from mutagen.id3 import APIC, ID3, TIT2
from mutagen.mp3 import MP3

from music_dup_lib import config
from music_dup_lib.core import file_processor as processing
from music_dup_lib.core.data_store import DataStore
from music_dup_lib.core.folder_scanner import FolderScanner
from music_dup_lib.models import FolderComparisonResult


def test_cache_streaming_keeps_json_bytes_and_previous_files_on_failure(tmp_path):
    store = DataStore(tmp_path / "folders.json", tmp_path / "pairs.pkl")
    data = {'א"\\': {"tags": ["א", None, True, 0.1]}, "b": {}}
    store.save_data({}, merge=False)
    assert store.music_cache_file.read_bytes() == b"{}"
    store.save_data(data)
    expected = json.dumps(data, ensure_ascii=False, separators=(",", ":")).encode()
    assert store.music_cache_file.read_bytes() == expected
    store.save_data({"bad": object()})
    assert store.music_cache_file.read_bytes() == expected

    row = FolderComparisonResult(Path("א"), Path("b"), {"title": 97}, 80, True,
                                 "ok", 31.7, "reason", "error", 0.5, 85.4)
    assert len(fields(row)) == len(row.__reduce_ex__(pickle.DEFAULT_PROTOCOL)[1])
    store.save_comparison_results([row])
    bad = FolderComparisonResult(Path("c"), Path("d"), {"bad": lambda: 1})
    store.save_comparison_results([bad])
    assert store.load_comparison_results() == {frozenset(("א", "b")): row}
    assert set(tmp_path.iterdir()) == {store.music_cache_file, store.comparison_cache_file}


def test_flac_reads_once_and_only_searches_first_five_for_covers(monkeypatch, tmp_path):
    processor = processing.FileProcessor(enable_hashing=False)
    scanner = FolderScanner(processor, DataStore(tmp_path / "cache", tmp_path / "comparisons"))
    names = [f"{i:02}.flac" for i in range(max(6, config.MIN_FILES_PER_FOLDER))]
    for name in names:
        (tmp_path / name).touch()
    calls, searches = [], []

    def read(path, easy=False):
        calls.append((path.name, easy))
        audio = FLAC.__new__(FLAC)
        audio.metadata_blocks = [StreamInfo.__new__(StreamInfo)]
        audio.tags = {"title": ["abc"], "ALBUMARTIST": ["band"], "USLT": ["words"]}
        if path.name in ("03.flac", "05.flac"):
            audio.add_picture(Picture())
        return audio

    monkeypatch.setattr(processing, "MutagenFile", read)
    monkeypatch.setattr(processor, "_extract_embedded_art_hash", lambda p: searches.append(p.name))
    folder = scanner._process_folder_candidate(scanner._build_folder_candidate(tmp_path, names))
    assert folder and all(f.has_lyrics and f.albumartist == "band" for f in folder.files)
    assert calls == [(name, True) for name in names]
    assert searches == ["03.flac"]


def test_art_skip_requires_negative_full_id3_parse(monkeypatch, tmp_path):
    processor = processing.FileProcessor(enable_hashing=False)
    path = tmp_path / "test.mp3"
    raw = MP3.__new__(MP3)
    raw.tags = ID3()
    raw.tags.add(TIT2(encoding=3, text=["song"]))
    monkeypatch.setattr(processing, "MutagenFile", lambda *_: raw)
    without_art = set()
    processor._augment_metadata_from_detailed_tags(path, {}, without_art=without_art)
    assert without_art == {path}
    raw.tags.add(APIC(data=b"picture"))
    without_art.clear()
    processor._augment_metadata_from_detailed_tags(path, {}, without_art=without_art)
    assert not without_art
