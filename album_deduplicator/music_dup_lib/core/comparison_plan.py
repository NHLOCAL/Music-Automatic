"""Plan same-length comparisons without allocating a row for every pair."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from itertools import combinations
from pathlib import Path
from typing import TYPE_CHECKING

from ..models import FolderComparisonResult, FolderInfo

if TYPE_CHECKING:
    from .comparison_engine import ComparisonEngine


@dataclass(slots=True, frozen=True)
class ComparisonRunStats:
    total_pairs: int = 0
    cached_pairs: int = 0
    computed_pairs: int = 0
    rejected_pairs_reused: int = 0


class ComparisonPlan:
    def __init__(
        self,
        engine: ComparisonEngine,
        folders: dict[Path, FolderInfo],
        cache: dict[frozenset[str], FolderComparisonResult],
    ):
        self.complete = True
        self.replay: list[tuple[int, Path, Path, FolderComparisonResult]] | None = None
        self._replayed_cache_count = 0
        self.engine = engine
        self.cache = cache
        groups: dict[int, list[FolderInfo]] = defaultdict(list)
        for folder in folders.values():
            if folder.files:
                groups[len(folder.files)].append(folder)
        # Input order within each group controls directional model features.
        self.groups = [groups[n] for n in sorted(groups) if len(groups[n]) > 1]
        self.total = sum(len(g) * (len(g) - 1) // 2 for g in self.groups)

    def __len__(self) -> int:
        return self.total

    def participating_paths(self) -> set[Path]:
        return {folder.path for group in self.groups for folder in group}

    def reuse_rejections(
        self, below_review: Callable[[FolderComparisonResult], bool]
    ) -> None:
        """Map sparse cache entries back to the exact order of combinations."""
        positions = {}
        start = 0
        for group in self.groups:
            n = len(group)
            for i, folder in enumerate(group):
                key = str(folder.path)
                if key in positions:
                    return
                positions[key] = start, n, i, folder.path
            start += n * (n - 1) // 2

        replay = []
        cached = 0
        for key, row in self.cache.items():
            if len(key) != 2 or row is None:
                return
            a, b = key
            if a not in positions or b not in positions:
                continue
            if positions[a] > positions[b]:
                a, b = b, a
            start, n, i, first = positions[a]
            other_start, _, j, second = positions[b]
            if start != other_start:
                continue
            if not row.is_identical_by_hash and row.ml_similarity_score is None:
                return
            cached += 1
            if (str(row.folder1_path) == a and str(row.folder2_path) == b
                    and below_review(row)):
                continue
            # The preceding i rows have lengths n-1, n-2, ..., n-i.
            ordinal = start + i * (2 * n - i - 1) // 2 + (j - i)
            replay.append((ordinal, first, second, row))
        self._replayed_cache_count = cached
        self.replay = sorted(replay)

    def __iter__(self) -> Iterator[FolderComparisonResult]:
        if self.replay is None:
            yield from self.results()
            return
        for _, first, second, row in self.replay:
            yield self.engine._clone_cached_result(row, first, second)
        self.engine.last_run_stats = ComparisonRunStats(
            self.total, self._replayed_cache_count, 0, self.total - self._replayed_cache_count
        )

    def results(
        self, progress: Callable[[int, int], None] | None = None
    ) -> Iterator[FolderComparisonResult]:
        cached = computed = 0
        for group in self.groups:
            for first, second in combinations(group, 2):
                previous = None
                if self.cache:
                    previous = self.cache.get(frozenset((str(first.path), str(second.path))))
                if previous is not None:
                    cached += 1
                    result = self.engine._clone_cached_result(previous, first.path, second.path)
                else:
                    computed += 1
                    result = self.engine.compare_two_folders(first, second)
                if result is not None:
                    yield result
                else:
                    self.complete = False
                if progress:
                    progress(cached + computed, self.total)
        self.engine.last_run_stats = ComparisonRunStats(self.total, cached, computed)
