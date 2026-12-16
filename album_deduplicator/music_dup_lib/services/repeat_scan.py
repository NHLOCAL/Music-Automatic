"""In-process evidence that uncached pairs were below the storage threshold."""

from __future__ import annotations

import hashlib
from dataclasses import dataclass, replace
from typing import TYPE_CHECKING

from .. import config
from ..core.comparison_plan import ComparisonPlan

if TYPE_CHECKING:
    from ..models import FolderComparisonResult
    from .analysis_orchestrator import AnalysisOptions
    from .scoring_service import ScoringService


def _limit(total: int) -> int:
    # Never retain a quadratic index for a dense library.
    return min(total // 4, 50_000)


@dataclass(frozen=True, slots=True)
class CompletedScan:
    inputs: bytes
    keys: frozenset[frozenset[str]]

    @classmethod
    def after_scoring(
        cls, inputs: bytes | None, plan: ComparisonPlan, updates: list[FolderComparisonResult]
    ) -> CompletedScan | None:
        if not inputs or not plan.complete or len(plan.cache) + len(updates) > _limit(len(plan)):
            return None
        # These keys must be present on disk on the next run. Failed writes,
        # removals, unrelated cache edits and profile changes invalidate reuse.
        keys = frozenset(plan.cache).union(
            frozenset((str(row.folder1_path), str(row.folder2_path))) for row in updates
        )
        return cls(inputs, keys)


def prepare_repeat(
    previous: CompletedScan | None,
    plan: ComparisonPlan,
    options: AnalysisOptions,
    scoring: ScoringService,
) -> bytes | None:
    model = scoring.ml_model
    model_digest = getattr(model, "model_digest", None)
    if (
        options.force_rescan
        or options.clear_cache
        or options.gemini_enabled
        or not model.model_loaded
        or not model_digest
        or not plan.total
        or len(plan.cache) > _limit(plan.total)
        or not config.MIN_SCORE_FOR_CACHING <= config.REVIEW_MIN_SIMILARITY
    ):
        return None

    # Process-local only. Retain neither scanned objects nor audio data.
    # Preserve dictionary and folder order: both metadata sums and ML inputs
    # can be directional. Quality is recomputed from these inputs on every run.
    settings = (
        model_digest,
        options.disable_hash,
        options.full_hash_scan,
        options.bitrate_mode,
        config.SIMILARITY_WEIGHTS,
        config.QUALITY_WEIGHTS,
        config.GENERIC_NAME_REDUCTION_FACTOR,
        config.GENERIC_NAME_SIMILARITY_THRESHOLD,
        config.BITRATE_SCORE_TOLERANCE,
        config.HIGH_BITRATE_TARGET,
        config.MID_BITRATE_TARGET,
        config.BASE_SCORE_ALGORITHMIC_WEIGHT,
        config.BASE_SCORE_ML_WEIGHT,
        config.MIN_SCORE_FOR_CACHING,
        config.REVIEW_MIN_SIMILARITY,
    )
    digest = hashlib.sha256(repr(settings).encode())
    for group in plan.groups:
        for folder in group:
            inputs = replace(folder, quality_score=None, quality_breakdown={})
            digest.update(repr(inputs).encode("utf-8", "surrogatepass"))
    fingerprint = digest.digest()
    if previous and previous.inputs == fingerprint and plan.cache.keys() == previous.keys:
        plan.reuse_rejections()
    return fingerprint
