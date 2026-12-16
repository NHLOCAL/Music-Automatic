from __future__ import annotations

import logging
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Dict, List, Optional

from .. import config
from ..core.comparison_engine import ComparisonEngine
from ..core.comparison_plan import ComparisonPlan
from ..core.data_store import DataStore
from ..core.file_processor import FileProcessor
from ..core.folder_scanner import FolderScanner
from ..models import FolderComparisonResult
from .dto import AnalysisCounts, AnalysisSnapshot
from .recommendation_service import RecommendationService
from .repeat_scan import CompletedScan, prepare_repeat
from .scoring_service import ScoringService

logger = logging.getLogger(__name__)


@dataclass
class AnalysisOptions:
    folders: List[Path]
    preferred_root: Optional[Path] = None
    preferred_roots: List[Path] = field(default_factory=list)
    use_preferred_roots: bool = True
    bitrate_mode: str = "128"
    force_rescan: bool = False
    clear_cache: bool = False
    gemini_enabled: bool = False
    gemini_api_key: Optional[str] = None
    disable_hash: bool = False
    full_hash_scan: bool = False


@dataclass
class AnalysisProgressEvent:
    step: str
    stage: str
    message: str
    human_message: str
    current: int
    total: int


ProgressHandler = Callable[[AnalysisProgressEvent], None]


@dataclass(frozen=True)
class DisplayProgress:
    """Opt into coalescing for interactive consumers, never for profilers."""

    handler: ProgressHandler

    def __call__(self, event: AnalysisProgressEvent) -> None:
        self.handler(event)


class AnalysisOrchestrator:
    def __init__(self, data_store: Optional[DataStore] = None):
        self._completed_scan: CompletedScan | None = None
        self.data_store = data_store or DataStore(
            music_cache_file=config.MUSIC_DATA_CACHE_FILE,
            comparison_cache_file=config.COMPARISON_RESULTS_CACHE_FILE,
        )

    def run(self, options: AnalysisOptions, progress_handler: Optional[ProgressHandler] = None) -> AnalysisSnapshot:
        self._emit(progress_handler, "setup", "מכין ניתוח", 0, 1)
        if options.clear_cache:
            cache_file = getattr(self.data_store, "comparison_cache_file", None)
            if cache_file is not None:
                cache_file.unlink(missing_ok=True)

        hash_strategy = self._hash_strategy_for_options(options)
        file_processor = FileProcessor(
            enable_hashing=not options.disable_hash,
            full_hash_scan=options.full_hash_scan,
        )
        folder_scanner = FolderScanner(
            file_processor=file_processor,
            data_store=self.data_store,
            force_rescan=options.force_rescan,
        )
        comparison_engine = ComparisonEngine(enable_hashing=not options.disable_hash)

        self._emit(progress_handler, "scan", "סורק תיקיות", 0, len(options.folders) or 1)
        scanned_folders = folder_scanner.scan_folders(options.folders)
        self._emit(progress_handler, "scan", "סריקה הושלמה", len(options.folders) or 1, len(options.folders) or 1)

        cached_results_map = {}
        # For a single prediction batch the existing list path is already bounded.
        n = len(scanned_folders)

        def report_match(current: int, total: int) -> None:
            self._emit(progress_handler, "matching", "מאתר התאמות בין אלבומים", current, total)

        progress_interval = 1
        if n * (n - 1) // 2 <= config.ML_PREDICTION_BATCH_SIZE:
            if not options.force_rescan and not options.clear_cache:
                cached_results_map = self.data_store.load_comparison_results(cache_profile=hash_strategy)
            comparison_results = comparison_engine.find_similar_folders(
                scanned_folders,
                progress_callback=report_match if progress_handler else None,
                cached_results_map=cached_results_map,
            )
        else:
            comparison_results = comparison_engine.plan_comparisons(scanned_folders, cached_results_map)
            # Group sizes completely determine eligible pairs. Keep the public
            # per-pair callback contract, but display just the discovery total
            # when the UI has explicitly requested coalesced progress.
            total = len(comparison_results)
            if total and isinstance(progress_handler, DisplayProgress):
                report_match(total, total)
                progress_interval = max(1, min(config.ML_PREDICTION_BATCH_SIZE, total // 1000))
            elif progress_handler:
                for index in range(1, total + 1):
                    report_match(index, total)
        compared_pairs_total = len(comparison_results)

        scoring_service = ScoringService(
            preferred_bitrate=options.bitrate_mode,
            use_gemini=options.gemini_enabled,
            gemini_api_key=options.gemini_api_key,
        )
        fingerprint = completed_scan = None
        if isinstance(comparison_results, ComparisonPlan):
            fingerprint, completed_scan = prepare_repeat(
                self._completed_scan, comparison_results, options, scoring_service, self.data_store, hash_strategy
            )
            cached_results_map = comparison_results.cache
        cache_updates = []

        def collect_update(entry: FolderComparisonResult) -> None:
            if cached_results_map:
                key = frozenset((str(entry.folder1_path), str(entry.folder2_path)))
                previous = cached_results_map.get(key)
                if previous == entry and (
                    str(previous.folder1_path) == str(entry.folder1_path)
                    and str(previous.folder2_path) == str(entry.folder2_path)
                ):
                    return
            cache_updates.append(entry)

        pair_analyses, warnings = scoring_service.apply_scores(
            comparison_results=comparison_results,
            all_folders=scanned_folders,
            cached_results_map=cached_results_map,
            progress_callback=None if progress_handler is None else lambda step, message, current, total: self._emit(
                progress_handler, step, message, current, total
            ),
            cache_result_callback=collect_update,
            progress_interval=progress_interval,
        )

        written_digest = None
        # A forced scan replaces the previous comparison set, even when
        # every former match is now below the cache threshold.
        if cache_updates or options.force_rescan:
            # A projected map is never a valid base for persistence.
            if completed_scan is not None:
                cached_results_map = self.data_store.load_comparison_results(cache_profile=hash_strategy)
                completed_scan = fingerprint = None
            extra = {"with_digest": True} if fingerprint and type(self.data_store) is DataStore else {}
            written_digest = self.data_store.save_comparison_results(
                cache_updates,
                cache_profile=hash_strategy,
                existing_results_map=cached_results_map,
                **extra,
            )

        if isinstance(comparison_results, ComparisonPlan) and completed_scan is None:
            completed_scan = CompletedScan.after_scoring(
                fingerprint, comparison_results, cache_updates,
                written_digest, scoring_service,
            )
        # Release pair and feature caches before constructing the review graph.
        del comparison_results, comparison_engine, scoring_service
        # Drop the callback's references without mutating a retained replay.
        cache_updates = []
        cached_results_map = {}
        recommendation_service = RecommendationService(
            preferred_root=options.preferred_root,
            preferred_roots=options.preferred_roots,
            use_preferred_roots=options.use_preferred_roots,
        )
        album_summaries = recommendation_service.build_album_summaries(scanned_folders)
        clusters = recommendation_service.build_clusters(
            folders=scanned_folders,
            pairs=pair_analyses,
            albums=album_summaries,
        )

        safe_clusters = sum(1 for cluster in clusters.values() if cluster.confidence_bucket == "safe")
        review_clusters = sum(1 for cluster in clusters.values() if cluster.confidence_bucket == "review")

        snapshot = AnalysisSnapshot(
            folders=scanned_folders,
            albums=album_summaries,
            pairs=pair_analyses,
            clusters=clusters,
            counts=AnalysisCounts(
                folders=len(scanned_folders),
                compared_pairs=compared_pairs_total,
                safe_clusters=safe_clusters,
                review_clusters=review_clusters,
            ),
            warnings=warnings,
        )
        self._completed_scan = completed_scan
        self._emit(progress_handler, "complete", "הניתוח הושלם", 1, 1)
        return snapshot

    def _hash_strategy_for_options(self, options: AnalysisOptions) -> str:
        if options.disable_hash:
            return "none"
        if options.full_hash_scan:
            return "full"
        return "partial"

    def _emit(
        self,
        progress_handler: Optional[ProgressHandler],
        step: str,
        message: str,
        current: int,
        total: int,
    ) -> None:
        if progress_handler is None:
            return
        progress_handler(
            AnalysisProgressEvent(
                step=step,
                stage=self._stage_for_step(step),
                message=message,
                human_message=self._human_message_for_step(step, message),
                current=current,
                total=total,
            )
        )

    def _stage_for_step(self, step: str) -> str:
        mapping = {
            "setup": "setup",
            "scan": "scan",
            "matching": "matching",
            "quality": "quality",
            "scoring": "compare",
            "complete": "complete",
        }
        return mapping.get(step, step)

    def _human_message_for_step(self, step: str, fallback: str) -> str:
        messages = {
            "setup": "מכין את סביבת העבודה וההגדרות לפני תחילת הסריקה.",
            "scan": "סורק תיקיות ומזהה אלבומים שאפשר להשוות.",
            "matching": "בודק אילו אלבומים דומים מספיק כדי להמשיך להשוואה עמוקה.",
            "quality": "מחשב איכות, עטיפות ונתוני שמע כדי להבין איזה עותק עדיף לשמור.",
            "scoring": "משווה בין האלבומים ובודק אם מדובר בכפילויות בטוחות או במקרים גבוליים.",
            "complete": "הניתוח הסתיים. אפשר להתחיל לעבור על הקבוצות הבטוחות והקבוצות שדורשות סקירה.",
        }
        return messages.get(step, fallback)
