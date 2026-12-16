"""Exercise the desktop resource mapping without the repository fallback."""
import shutil
import subprocess
import sys
from pathlib import Path



def test_desktop_model_predicts_in_isolated_backend(tmp_path):
    project = Path(__file__).resolve().parents[1]
    shutil.copytree(project / "music_dup_lib", tmp_path / "music_dup_lib", ignore=shutil.ignore_patterns("__pycache__"))
    (tmp_path / "data").mkdir()
    shutil.copyfile(project.parent / "similarity_model/models/lgbm_regressor_model.joblib", tmp_path / "data/lgbm_regressor_model.joblib")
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
"""], cwd=tmp_path, check=True)
