from pathlib import Path
from unittest.mock import Mock, patch

from similarity_model.src import data_preparation as dp


def test_batches_preserve_order_skip_cached_and_isolate_failures():
    model = Mock(model_loaded=True, prediction_batch_size=3)
    model.predict_similarities_for_pairs.side_effect = [[5.0, None], [0.0]]
    model.predict_similarity_for_pair.return_value = 81.0
    rows = [(i, "left", "right", dp.FolderComparisonResult(Path("a"), Path("b"))) for i in range(4)]
    rows[1][3].ml_similarity_score = 90.0
    scored = list(dp._score_batches(iter(rows), model))
    assert [row[0] for row in scored] == [0, 1, 2, 3]
    assert [row[3].ml_similarity_score for row in scored] == [5.0, 90.0, 81.0, 0.0]
    assert model.predict_similarities_for_pairs.call_count == 2
    model.predict_similarity_for_pair.assert_called_once_with(*rows[2][1:])


def test_folder_statistics_are_reused_only_within_dataset():
    folders = [dp.FolderInfo(Path(name), name, "root") for name in "abc"]
    expected = [dp.extract_features_for_pair(folders[0], other, None) for other in folders[1:]]
    with patch.object(dp, "_calculate_folder_stats", wraps=dp._calculate_folder_stats) as calculate:
        cache = {}
        actual = [dp.extract_features_for_pair(folders[0], other, None, stats_cache=cache) for other in folders[1:]]
        assert calculate.call_count == 3
    dp.pd.testing.assert_frame_equal(dp.pd.DataFrame(actual), dp.pd.DataFrame(expected), check_exact=True)
