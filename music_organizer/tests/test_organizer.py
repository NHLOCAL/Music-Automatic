from pathlib import Path

from mutagen.easyid3 import EasyID3

from music_organizer import organizer


def write_track(path, **tags):
    path.write_bytes(b"audio payload")
    audio = EasyID3()
    for name, value in tags.items():
        audio[name] = value
    audio.save(path)


def test_repairs_repeated_metadata_once_without_rewriting_valid_tracks(tmp_path, monkeypatch):
    for i in range(6):
        write_track(tmp_path / f"{i}.mp3", artist="àáâ", albumartist="àáâ", title=f"song{i}", album="תקין")
    unchanged = tmp_path / "ok.mp3"
    write_track(unchanged, title="כותרת", genre="Jazz")
    before = unchanged.read_bytes()
    calls = []
    original = organizer.fix_jibrish

    def trace(value):
        calls.append(value)
        return original(value)

    monkeypatch.setattr(organizer, "fix_jibrish", trace)
    manager = organizer.FixNames(tmp_path)
    manager.run_func("fix_jibrish_files")
    assert calls == ["àáâ"]
    assert len(manager.files_procces) == 6
    for name in manager.files_procces:
        tags = EasyID3(name)
        assert tags["artist"] == tags["albumartist"] == ["אבג"]
        assert tags["title"] == ["song" + Path(name).stem]
        assert tags["album"] == ["תקין"]
        assert Path(name).read_bytes().endswith(b"audio payload")
    assert unchanged.read_bytes() == before
    manager.run_func("fix_jibrish_files")
    assert not manager.files_procces


def test_track_title_filename_and_reported_paths(tmp_path):
    track = tmp_path / "TrAcK X.MP3"
    write_track(track, title="LONG Track 1", album="Album")
    no_title = tmp_path / "other.mp3"
    write_track(no_title, album="Untitled")
    before = no_title.read_bytes()
    manager = organizer.FixNames(tmp_path)
    manager.run_func("fix_track_names")
    assert manager.files_procces == {str(track)}
    renamed = tmp_path / "רצועה x.MP3"
    assert EasyID3(renamed)["title"] == ["long רצועה 1"]
    assert EasyID3(renamed)["album"] == ["Album"]
    assert no_title.read_bytes() == before
