from unittest.mock import Mock

import numpy as np
import pandas as pd
import pytest


@pytest.mark.parametrize("with_shap", [False, True])
def test_main_reuses_predictions_for_metrics_and_outliers(monkeypatch, with_shap):
    monkeypatch.setenv("MPLBACKEND", "Agg")
    from similarity_model.src import evaluate_model as evaluation

    x = pd.DataFrame({"duration": [5.0, 7.0]}, index=[3, 10])
    y = pd.Series([50.0, 12.0], index=x.index)
    predicted = np.array([51.0, 21.0])
    model = Mock(feature_name_=["duration"])
    model.predict.return_value = predicted
    monkeypatch.setattr(evaluation, "load_model", lambda path: model)
    monkeypatch.setattr(evaluation, "load_and_prepare_test_data", lambda *_: (x, y, x))
    monkeypatch.setattr(evaluation, "plot_and_print_global_feature_importances", Mock())
    monkeypatch.setattr(evaluation.sns, "histplot", Mock())
    monkeypatch.setattr(evaluation.plt, "show", lambda: evaluation.plt.close())
    explainer = Mock()
    explainer.shap_values.return_value = np.array([[0.5]])
    create = Mock(return_value=explainer, side_effect=None if with_shap else ValueError("unavailable"))
    monkeypatch.setattr(evaluation.shap, "TreeExplainer", create)
    captured = []
    monkeypatch.setattr(evaluation.pyperclip, "copy", captured.append)
    evaluation.main()

    model.predict.assert_called_once_with(x)
    assert len(captured) == 1
    assert "נמצאו 1" in captured[0]
    if with_shap:
        assert "21.000" in captured[0]
        assert list(explainer.shap_values.call_args.args[0].index) == [10]
    else:
        explainer.shap_values.assert_not_called()
