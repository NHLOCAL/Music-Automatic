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


class ComparisonPlan:
    def __init__(
        self,
        engine: ComparisonEngine,
        folders: dict[Path, FolderInfo],
        cache: dict[frozenset[str], FolderComparisonResult],
    ):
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

    def __iter__(self) -> Iterator[FolderComparisonResult]:
        yield from self.results()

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
                if progress:
                    progress(cached + computed, self.total)
        self.engine.last_run_stats = ComparisonRunStats(self.total, cached, computed)
