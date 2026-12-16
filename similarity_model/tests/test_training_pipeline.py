import numpy as np
import pandas as pd
import pytest


@pytest.mark.parametrize("reverse", [False, True])
def test_loaders_keep_exact_feature_and_label_order(tmp_path, reverse):
    from similarity_model.src import train_model, train_model_full

    frame = pd.DataFrame({"first": [3.0, 5.0], "second": [9, 8], "label": [10, 4], "info": ["a", "b"]})
    test = frame[frame.columns[::-1]] if reverse else frame
    frame.to_csv(tmp_path / "train.csv", index=False)
    test.to_csv(tmp_path / "test.csv", index=False)
    for module in (train_model, train_model_full):
        x1, x2, y1, y2, names, original, original_test = module.load_and_prepare_data(
            tmp_path / "train.csv", tmp_path / "test.csv", "label", ["label", "info"]
        )
        assert names == ["first", "second"]
        for x in (x1, x2):
            pd.testing.assert_frame_equal(x, frame[names])
        for y in (y1, y2):
            pd.testing.assert_series_equal(y, frame["label"])
        pd.testing.assert_frame_equal(original, frame)
        pd.testing.assert_frame_equal(original_test, test)


def test_tuning_preserves_best_parameters_without_extra_full_fit(monkeypatch):
    from sklearn.model_selection import GridSearchCV

    from similarity_model.src import train_model_full as training

    x = pd.DataFrame({"first": np.arange(120), "second": np.arange(120) % 7})
    y = (x["first"] + x["second"] * 10) % 61
    train, test = x.iloc[:90], x.iloc[90:]
    y_train, y_test = y.iloc[:90], y.iloc[90:]
    runs = []

    def compact_grid(estimator, grid, **kwargs):
        # Exercise real LightGBM and CV on two candidates without doing
        # the full 1,944-fit tuning run in unit tests.
        estimator.set_params(n_estimators=5, n_jobs=1, min_child_samples=5)
        assert kwargs["refit"] is False
        options = dict(kwargs, refit=bool(runs))
        search = GridSearchCV(estimator, {"learning_rate": grid["learning_rate"][:2]}, **options)
        runs.append(search)
        return search

    monkeypatch.setattr(training, "GridSearchCV", compact_grid)
    first = training.tune_hyperparameters_gridsearch(train, y_train, test, y_test, 42)
    previous = training.tune_hyperparameters_gridsearch(train, y_train, test, y_test, 42)
    assert first == previous
    assert not hasattr(runs[0], "best_estimator_") and hasattr(runs[1], "best_estimator_")
    np.testing.assert_array_equal(runs[0].cv_results_["mean_test_score"], runs[1].cv_results_["mean_test_score"])
