from pathlib import Path

import numpy as np

from music_dup_lib.external.ml_similarity_model import MLSimilarityModel
from music_dup_lib.models import FolderComparisonResult


class DummyPredictor:
    def __init__(self):
        self.calls = []
        self.n_jobs = -1

    def set_params(self, **kwargs):
        if "n_jobs" in kwargs:
            self.n_jobs = kwargs["n_jobs"]
        return self

    def predict(self, matrix):
        self.calls.append(matrix.copy())
        return np.asarray([101.0] * len(matrix), dtype=np.float64)


def test_ml_similarity_model_limits_runtime_threads():
    predictor = DummyPredictor()

    model = MLSimilarityModel.__new__(MLSimilarityModel)
    model.model = predictor
    model.max_prediction_threads = 3

    model._configure_model_runtime()

    assert predictor.n_jobs == 3


def test_ml_similarity_model_batches_numpy_predictions(monkeypatch):
    predictor = DummyPredictor()

    model = MLSimilarityModel.__new__(MLSimilarityModel)
    model.model = predictor
    model.model_loaded = True
    model.prediction_batch_size = 2
    model._folder_feature_cache = {}

    feature_rows = [
        [1.0, 2.0, 3.0],
        [4.0, 5.0, 6.0],
        [7.0, 8.0, 9.0],
    ]

    row_iter = iter(feature_rows)
    monkeypatch.setattr(model, "_build_feature_vector", lambda *args, **kwargs: next(row_iter))

    pair = FolderComparisonResult(folder1_path=Path("C:/music/A"), folder2_path=Path("D:/music/B"))
    pair_inputs = [
        (object(), object(), pair),
        (object(), object(), pair),
        (object(), object(), pair),
    ]

    scores = model.predict_similarities_for_pairs(pair_inputs)

    assert scores == [100.0, 100.0, 100.0]
    assert [call.shape for call in predictor.calls] == [(2, 3), (1, 3)]


def test_feature_offsets_follow_training_schema_including_metadata():
    from music_dup_lib.models import FileInfo, FolderInfo

    model = MLSimilarityModel.__new__(MLSimilarityModel)
    model._folder_feature_cache = {}
    columns = model.EXPECTED_FEATURE_NAMES_ORDERED
    for field, index in model._triples:
        assert columns[index : index + 3] == [f"f1_{field}", f"f2_{field}", f"diff_{field}"]

    first = FolderInfo(Path("one"), "one", "root", avg_bitrate=192, quality_score=81)
    first.files.append(FileInfo("f", Path("one/f"), ".mp3", 5, duration=140))
    second = FolderInfo(Path("two"), "two", "other", avg_bitrate=128, quality_score=None)
    second.files.append(FileInfo("g", Path("two/g"), ".mp3", 4, duration=105))
    result = FolderComparisonResult(first.path, second.path, similarity_scores={
        "title": 0.75, "other_files_similarity": 0.5,
        "additional_metadata_details": {"genre": 1.0, "unknown": 0.5, "date": 0.0}
    })
    vector = model._build_feature_vector(first, second, result)
    values = dict(zip(columns, vector, strict=True))
    assert values["f1_avg_bitrate"] == 192
    assert values["f2_avg_bitrate"] == 128
    assert values["diff_avg_bitrate"] == 64
    assert values["ratio_total_duration"] == .75
    assert values["diff_quality_score"] == 81
    assert values["comp_title_similarity"] == .75
    assert values["comp_other_files_similarity"] == .5
    assert values["comp_add_meta_sim_genre"] == 1
    assert values["comp_avg_add_meta_similarity"] == .5
    assert values["comp_count_high_add_meta_similarity"] == 1


def test_prediction_batches_are_bounded_and_keep_offsets_on_failures(monkeypatch):
    from music_dup_lib.models import FolderInfo

    model = MLSimilarityModel.__new__(MLSimilarityModel)
    model.model_loaded = True
    model.prediction_batch_size = 2
    inputs, batches = [], []

    def make_row(*args):
        inputs.append(1)
        if len(inputs) == 2:
            return None
        return [float(len(inputs)), np.nan, np.inf, -np.inf]

    class Predictor:
        def predict(self, matrix):
            assert not np.any(matrix[:, 1:])
            batches.append((len(inputs), matrix[:, 0].tolist()))
            if len(batches) == 2:
                raise RuntimeError("batch unavailable")
            return matrix[:, 0]

    model.model = Predictor()
    monkeypatch.setattr(model, "_build_feature_vector", make_row)
    a = FolderInfo(Path("A"), "A", "root")
    b = FolderInfo(Path("B"), "B", "root")
    row = (a, b, FolderComparisonResult(a.path, b.path))
    assert model.predict_similarities_for_pairs([row] * 6) == [1, None, 3, None, None, None]
    assert batches == [(3, [1.0, 3.0]), (5, [4.0, 5.0])]
