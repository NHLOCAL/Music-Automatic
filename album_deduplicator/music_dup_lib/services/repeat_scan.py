"""In-process evidence that uncached pairs were below the storage threshold."""

from __future__ import annotations

import hashlib
import marshal
from dataclasses import dataclass, fields
from operator import attrgetter
from typing import TYPE_CHECKING

from .. import config
from ..core.comparison_plan import ComparisonPlan
from ..core.data_store import DataStore
from ..models import FileInfo, FolderInfo

if TYPE_CHECKING:
    from ..models import FolderComparisonResult
    from .analysis_orchestrator import AnalysisOptions
    from .scoring_service import ScoringService


# Capture every field except paths (encoded separately), files and the
# quality scores which are recomputed. Keep this in sync automatically
# as new input fields are added to the dataclasses.
_folder_values = attrgetter(*(
    f.name for f in fields(FolderInfo)
    if f.name not in {"path", "files", "quality_score", "quality_breakdown"}
))
_track_values = attrgetter(*(f.name for f in fields(FileInfo) if f.name != "filepath"))


def _limit(total: int) -> int:
    # Never retain a quadratic index for a dense library.
    return min(total // 4, 50_000)


@dataclass(frozen=True, slots=True)
class CompletedScan:
    inputs: bytes
    keys: frozenset[frozenset[str]]
    file_digest: bytes | None = None
    review_rows: dict[frozenset[str], FolderComparisonResult] | None = None
    cached_count: int = 0

    @classmethod
    def after_scoring(
        cls, inputs: bytes | None, plan: ComparisonPlan, updates: list[FolderComparisonResult],
        written_digest: bytes | None, scoring: ScoringService,
    ) -> CompletedScan | None:
        if not inputs or not plan.complete or len(plan.cache) + len(updates) > _limit(len(plan)):
            return None
        # These keys must be present on disk on the next run. Failed writes,
        # removals, unrelated cache edits and profile changes invalidate reuse.
        merged = plan.cache.copy()
        for row in updates:
            merged[frozenset((str(row.folder1_path), str(row.folder2_path)))] = row
        keys = frozenset(merged)
        if written_digest and len(keys) >= 1024:
            # Only the rows needed by the next scoring pass survive. Use
            # exactly the same ordering, repair and eligibility checks as
            # a replay from disk. Never keep another full comparison map.
            plan.cache = merged
            plan.reuse_rejections(scoring.cached_below_review)
            if plan.replay is not None and len(plan.replay) <= 1024:
                rows = {frozenset((str(a), str(b))): row for _, a, b, row in plan.replay}
                return cls(inputs, keys, written_digest, rows, plan.replayed_cache_count)
        return cls(inputs, keys)


def _fingerprint(plan: ComparisonPlan, options: AnalysisOptions, scoring: ScoringService) -> bytes | None:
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
            tracks = [(str(track.filepath), _track_values(track)) for track in folder.files]
            inputs = (str(folder.path), _folder_values(folder), tracks)
            try:
                # v2 preserves numeric values and dict order, with no memo of
                # shared references. This is only hashed, never persisted or read.
                digest.update(marshal.dumps(inputs, 2))
            except (TypeError, ValueError, OverflowError):
                return None
    return digest.digest()


def prepare_repeat(
    previous: CompletedScan | None,
    plan: ComparisonPlan,
    options: AnalysisOptions,
    scoring: ScoringService,
    store: DataStore,
    profile: str,
) -> tuple[bytes | None, CompletedScan | None]:
    """Load complete cache rows unless a verified sparse projection is sufficient."""
    if options.force_rescan or options.clear_cache:
        return None, None
    can_check_file = (
        previous is not None
        and previous.file_digest is not None
        and previous.review_rows is not None
        and type(store) is DataStore
    )
    fingerprint = _fingerprint(plan, options, scoring) if can_check_file else None
    if (can_check_file and previous.inputs == fingerprint
            and store.comparison_file_matches(previous.file_digest)):
        plan.cache = previous.review_rows
        plan.reuse_rejections(scoring.cached_below_review)
        if plan.replay is not None:
            plan.replayed_cache_count = previous.cached_count
            return fingerprint, previous

    plan.cache = store.load_comparison_results(cache_profile=profile)
    if not can_check_file:
        fingerprint = _fingerprint(plan, options, scoring)
    if previous and previous.inputs == fingerprint and plan.cache.keys() == previous.keys:
        plan.reuse_rejections(scoring.cached_below_review)
    return fingerprint, None
