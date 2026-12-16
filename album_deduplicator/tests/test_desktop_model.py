"""Exercise the desktop resource mapping without the repository fallback."""
import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest


def test_desktop_model_predicts_in_isolated_backend(tmp_path):
    frontend = Path(__file__).resolve().parents[1] / "frontend"
    node = shutil.which("node")
    if not node:
        pytest.skip("Desktop packaging checks require Node.js")
    resources = json.loads(subprocess.check_output(
        [node, "-p", "JSON.stringify(require('./electron-builder.config.cjs').extraResources)"],
        cwd=frontend,
    ))
    for resource in resources:
        source = frontend / resource["from"]
        dest = tmp_path / resource["to"]
        if dest.name == "music_dup_lib":
            shutil.copytree(source, dest, ignore=shutil.ignore_patterns("__pycache__"))
        elif dest.suffix == ".joblib":
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source, dest)

    subprocess.run([sys.executable, "-I", "-c", """
import sys
from pathlib import Path
sys.path.insert(0, str(Path.cwd()))
from music_dup_lib import config
from music_dup_lib.external.ml_similarity_model import MLSimilarityModel
from music_dup_lib.models import FolderInfo, FolderComparisonResult
model = MLSimilarityModel()
assert model.model_loaded and model.resolved_model_path == config.ML_MODEL_FILE
a = FolderInfo(Path('a'), 'a', 'root')
b = FolderInfo(Path('b'), 'b', 'root')
score = model.predict_similarity_for_pair(a, b, FolderComparisonResult(a.path, b.path))
assert score is not None and 0 <= score <= 100
"""], cwd=tmp_path / "backend-source", check=True)
