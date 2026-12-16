export function formatPercent(value) {
  if (value === null || value === undefined) return "ללא נתון";
  return `${Number(value).toFixed(1)}/100`;
}
export function formatScore(value) {
  if (value === null || value === undefined) return "ללא נתון";
  return `${Number(value).toFixed(1)}`;
}
export function formatRatio(value) {
  if (value === null || value === undefined) return "ללא נתון";
  return `${Math.round(Number(value) * 100)}%`;
}
export function formatDuration(value) {
  if (!value) return "ללא נתון";
  const minutes = Math.floor(value / 60);
  const seconds = Math.round(value % 60)
    .toString()
    .padStart(2, "0");
  return `${minutes}:${seconds}`;
}
export function formatBitrate(value) {
  if (value === null || value === undefined) return "ללא נתון";
  return `${Math.round(Number(value))} kbps`;
}
export function formatSizeMb(value) {
  if (value === null || value === undefined) return "0 MB";
  if (value >= 1024) return `${(value / 1024).toFixed(2)} GB`;
  return `${Number(value).toFixed(1)} MB`;
}

export const METRICS = [
  { key: "quality_score", label: "דירוג איכות מומלץ", type: "percent" },
  { key: "avg_bitrate", label: "איכות שמע (Bitrate)", type: "bitrate" },
  { key: "file_count", label: "כמות קבצים", type: "count" },
  { key: "total_size_mb", label: "גודל התיקייה", type: "size" },
  { key: "lossless_ratio", label: "קובצי אודיו ללא כיווץ", type: "ratio" },
  { key: "lyrics_ratio", label: "מילים מובנות לשירים", type: "ratio" },
];

export function formatMetricValue(type, value) {
  if (type === "percent") return formatPercent(value);
  if (type === "ratio") return formatRatio(value);
  if (type === "bitrate") return formatBitrate(value);
  if (type === "size") return formatSizeMb(value);
  if (type === "duration") return formatDuration(value);
  if (type === "count") {
    if (value === null || value === undefined) return "ללא נתון";
    return String(value);
  }
  if (value === null || value === undefined) return "ללא נתון";
  return String(value);
}

export function hasClusterDecision(decisions, clusterId) {
  return Object.prototype.hasOwnProperty.call(decisions, clusterId);
}

export function hasExplicitKeeperDecision(cluster, decisions = {}) {
  if (!cluster) return false;
  return hasClusterDecision(decisions, cluster.cluster_id) && decisions[cluster.cluster_id] !== null;
}

export function getActiveKeeperId(cluster, decisions = {}) {
  if (!cluster) return null;
  if (hasClusterDecision(decisions, cluster.cluster_id)) {
    return decisions[cluster.cluster_id] ?? null;
  }
  return cluster.recommended_keeper_id ?? null;
}

export function getVisibleAlbumCount(cluster) {
  return cluster?.albums?.filter((album) => !album.is_deleted).length ?? 0;
}

export function isClusterCompleted(cluster) {
  return getVisibleAlbumCount(cluster) < 2;
}

export function clusterMatchesReviewTab(cluster, selectedTab) {
  const isCompleted = isClusterCompleted(cluster);
  if (selectedTab === "completed") return isCompleted;
  if (isCompleted) return false;
  if (selectedTab === "all") return true;
  return cluster?.confidence_bucket === selectedTab;
}

export function getClusterDisplayTitle(cluster) {
  if (!cluster?.albums?.length) return "קבוצת השוואה";
  const names = Array.from(
    new Set(
      cluster.albums
        .filter((album) => !album.is_deleted)
        .map((album) => album.name?.trim())
        .filter(Boolean),
    ),
  );
  if (!names.length) return "קבוצת השוואה";
  if (names.length === 1) return names[0];
  if (names.length === 2) return `${names[0]} vs ${names[1]}`;
  return `${names[0]} ועוד ${names.length - 1} עותקים`;
}

export function getClusterListSubtitle(cluster) {
  const albumCount = getVisibleAlbumCount(cluster);
  return `${albumCount} עותקים להשוואה`;
}

export function findClusterPair(cluster, folderAId, folderBId) {
  if (!cluster || !folderAId || !folderBId) return null;
  const pairs = Array.isArray(cluster.pairs) ? cluster.pairs : [];
  return (
    pairs.find((pair) => (
      (pair.folder1_id === folderAId && pair.folder2_id === folderBId)
      || (pair.folder1_id === folderBId && pair.folder2_id === folderAId)
    )) ?? null
  );
}

export function getRepresentativeClusterPair(cluster, preferredFolderId = null) {
  if (!cluster) return null;
  const pairs = Array.isArray(cluster.pairs) ? cluster.pairs : [];
  if (!pairs.length) return null;

  let best = null;
  let foundPreferred = false;
  for (const pair of pairs) {
    const preferred = Boolean(preferredFolderId)
      && (pair.folder1_id === preferredFolderId || pair.folder2_id === preferredFolderId);
    if (foundPreferred && !preferred) continue;
    if (!best || (preferred && !foundPreferred) || comparePairs(pair, best) < 0) {
      best = pair;
      foundPreferred = preferred;
    }
  }
  return best;
}

function comparePairs(left, right) {
  if (left.final_score !== right.final_score) return left.final_score - right.final_score;
  if (left.is_identical_by_hash !== right.is_identical_by_hash) {
    return left.is_identical_by_hash ? -1 : 1;
  }
  return left.pair_id.localeCompare(right.pair_id, "he");
}

export function getPairAlbumsLabel(pair, albums = []) {
  if (!pair) return "זוג לא ידוע";
  const albumsById = new Map(albums.map((album, index) => [album.folder_id, { album, index }]));
  const left = albumsById.get(pair.folder1_id);
  const right = albumsById.get(pair.folder2_id);

  const leftLabel = left?.album?.name?.trim() || (left ? getAlbumOrdinalLabel(left.index) : pair.folder1_id);
  const rightLabel = right?.album?.name?.trim() || (right ? getAlbumOrdinalLabel(right.index) : pair.folder2_id);
  return `${leftLabel} ↔ ${rightLabel}`;
}

export function getAlbumOrdinalLabel(index) {
  return `עותק ${index + 1}`;
}

export function getClusterStatusMeta(cluster, hasDecision) {
  if (!cluster) {
    return { label: "ממתין לסקירה", tone: "neutral" };
  }
  if (isClusterCompleted(cluster)) {
    return { label: "הושלם", tone: "success" };
  }
  if (cluster.confidence_bucket === "safe") {
    return cluster.resolution_state === "auto" || hasDecision
      ? { label: "בטוח למחיקה", tone: "success" }
      : { label: "דורש אישור מחיקה", tone: "warning" };
  }
  if (hasDecision) {
    return { label: "נבדק ומוכן", tone: "success" };
  }
  return { label: "ממתין לסקירה", tone: "neutral" };
}

export function getMetricWinners(albums) {
  const winners = {};
  METRICS.forEach((metric) => {
    const candidates = albums
      .filter((album) => !album.is_deleted && album[metric.key] !== null && album[metric.key] !== undefined)
      .map((album) => ({ albumId: album.folder_id, value: album[metric.key] }));
    if (!candidates.length) {
      winners[metric.key] = null;
      return;
    }
    const values = candidates.map((candidate) => candidate.value);
    const max = Math.max(...values);
    const min = Math.min(...values);
    winners[metric.key] = max === min ? null : candidates.find((candidate) => candidate.value === max)?.albumId ?? null;
  });
  return winners;
}

export function buildTrackComparisonRows(albums) {
  const rows = new Map();
  albums.forEach((album) => {
    const tracks = Array.isArray(album.tracks) ? album.tracks : [];
    tracks.forEach((track) => {
      const key = [track.title || track.filename, track.artist || "", Math.round(track.duration || 0)].join("|");
      if (!rows.has(key)) {
        rows.set(key, {
          key,
          title: track.title || track.filename,
          artist: track.artist || "אמן לא ידוע",
          duration: track.duration,
          entries: {},
        });
      }
      rows.get(key).entries[album.folder_id] = {
        track_index: track.track_index,
        filename: track.filename,
        filepath: track.filepath,
        title: track.title || track.filename,
        artist: track.artist || "אמן לא ידוע",
        duration: track.duration,
        size_mb: track.size_mb,
        bitrate: track.bitrate,
        stream_url: track.stream_url,
      };
    });
  });
  return Array.from(rows.values()).sort((a, b) => a.title.localeCompare(b.title, "he"));
}

function normalizeTrackValue(field, value) {
  if (value === null || value === undefined || value === "") return null;
  if (field === "duration") return Math.round(Number(value));
  if (field === "size_mb") return Number(value).toFixed(2);
  if (field === "bitrate") return Math.round(Number(value));
  return String(value).trim().toLocaleLowerCase("he");
}

export function getTrackFieldTone(row, albumIds, field) {
  const values = albumIds
    .map((albumId) => row.entries[albumId])
    .filter(Boolean)
    .map((entry) => normalizeTrackValue(field, entry[field]))
    .filter((value) => value !== null);
  if (values.length <= 1) return "same";
  return new Set(values).size === 1 ? "same" : "different";
}

export function getTrackRowTone(row, albumIds) {
  const comparableFields = ["title", "filename", "duration", "size_mb", "bitrate"];
  return comparableFields.some((field) => getTrackFieldTone(row, albumIds, field) === "different")
    ? "different"
    : "same";
}

function getDeleteSelectionLabel(selectionSource) {
  if (selectionSource === "auto") return "נבחר אוטומטית";
  if (selectionSource === "user_selected") return "נבחר ידנית";
  if (selectionSource === "deleted") return "כבר הועבר";
  return "ממתין";
}

function getDeleteSelectionTone(selectionSource) {
  if (selectionSource === "auto") return "warning";
  if (selectionSource === "user_selected") return "neutral";
  if (selectionSource === "deleted") return "success";
  return "neutral";
}

function getFinalizeGroupStatus({ pendingCount, deletedCount, failedCount, keeper }) {
  if (failedCount > 0) {
    return { label: "דורש טיפול", tone: "danger" };
  }
  if (pendingCount > 0 && deletedCount > 0) {
    return { label: "בוצע חלקית", tone: "warning" };
  }
  if (pendingCount > 0) {
    return { label: "מוכן להעברה", tone: "warning" };
  }
  if (deletedCount > 0) {
    return { label: "הועבר לסל המחזור", tone: "success" };
  }
  if (keeper) {
    return { label: "נשמר בלבד", tone: "neutral" };
  }
  return { label: "ללא הכרעה", tone: "neutral" };
}

export function mergeDeleteAttemptResults(previousResults, executionResults = []) {
  const next = { ...previousResults };
  executionResults.forEach((result) => {
    next[result.folder_id] = result;
  });
  return next;
}

export function buildDeletionWorkflowModel(clusters = [], preview = null, decisions = {}, deleteAttemptResults = {}) {
  const safePreview = preview ?? { items: [], total_count: 0, total_size_mb: 0, auto_selected_count: 0, manual_selected_count: 0 };
  const previewItems = Array.isArray(safePreview.items) ? safePreview.items : [];
  const previewByCluster = new Map();
  const previewByFolderId = new Map();

  previewItems.forEach((item) => {
    previewByFolderId.set(item.folder_id, item);
    const group = previewByCluster.get(item.cluster_id) ?? [];
    group.push(item);
    previewByCluster.set(item.cluster_id, group);
  });

  const deleteAttemptMap = new Map(Object.entries(deleteAttemptResults));

  const allGroups = clusters
    .map((cluster, index) => {
      const activeKeeperId = getActiveKeeperId(cluster, decisions);
      const albums = Array.isArray(cluster.albums) ? cluster.albums : [];
      const previewItemsForCluster = previewByCluster.get(cluster.cluster_id) ?? [];
      const pendingFolderIds = new Set(previewItemsForCluster.map((item) => item.folder_id));

      const keeper = activeKeeperId
        ? albums.find((album) => album.folder_id === activeKeeperId) ?? null
        : null;

      const albumsById = new Map();
      if (previewItemsForCluster.length) {
        for (const album of albums) {
          if (!albumsById.has(album.folder_id)) albumsById.set(album.folder_id, album);
        }
      }
      const pending = previewItemsForCluster
        .map((item) => {
          const album = albumsById.get(item.folder_id);
          if (!album) return null;
          return {
            ...album,
            estimated_size_mb: item.estimated_size_mb ?? album.total_size_mb,
            selection_source: item.selection_source,
            status_label: getDeleteSelectionLabel(item.selection_source),
            status_tone: getDeleteSelectionTone(item.selection_source),
          };
        })
        .filter(Boolean);

      const deleted = albums
        .filter((album) => album.is_deleted)
        .map((album) => ({
          ...album,
          status_label: "כבר הועבר",
          status_tone: "success",
        }));

      const failed = albums
        .filter((album) => !album.is_deleted && !pendingFolderIds.has(album.folder_id))
        .map((album) => {
          const attempt = deleteAttemptMap.get(album.folder_id);
          if (!attempt || attempt.success) return null;
          return {
            ...album,
            status_label: "העברה נכשלה",
            status_tone: "danger",
            failure_message: attempt.message,
          };
        })
        .filter(Boolean);

      const failedFolderIds = new Set(failed.map((album) => album.folder_id));
      const additionalKeptCopies = albums.filter((album) => (
        !album.is_deleted
        && album.folder_id !== activeKeeperId
        && !pendingFolderIds.has(album.folder_id)
        && !failedFolderIds.has(album.folder_id)
      ));

      const status = getFinalizeGroupStatus({
        pendingCount: pending.length,
        deletedCount: deleted.length,
        failedCount: failed.length,
        keeper,
      });

      const deletedSizeMb = deleted.reduce((sum, album) => sum + (album.total_size_mb ?? 0), 0);
      const pendingSizeMb = pending.reduce((sum, album) => sum + (album.estimated_size_mb ?? album.total_size_mb ?? 0), 0);

      return {
        cluster,
        order: index,
        activeKeeperId,
        keeper,
        pending,
        deleted,
        failed,
        additionalKeptCopies,
        pendingCount: pending.length,
        deletedCount: deleted.length,
        failedCount: failed.length,
        pendingSizeMb,
        deletedSizeMb,
        totalAlbums: albums.length,
        hasPendingActions: pending.length > 0,
        status,
      };
    })
    .filter((group) => group.totalAlbums > 0)
    .sort((left, right) => {
      if (left.hasPendingActions !== right.hasPendingActions) return left.hasPendingActions ? -1 : 1;
      if (left.failedCount !== right.failedCount) return right.failedCount - left.failedCount;
      if (left.deletedCount !== right.deletedCount) return right.deletedCount - left.deletedCount;
      return left.order - right.order;
    });

  const pendingGroups = allGroups.filter((group) => group.pendingCount > 0 || group.failedCount > 0);
  const historyGroups = allGroups.filter((group) => group.deletedCount > 0);
  const visibleGroups = allGroups.filter((group) => group.pendingCount > 0 || group.deletedCount > 0 || group.failedCount > 0);

  const deletedCount = allGroups.reduce((sum, group) => sum + group.deletedCount, 0);
  const deletedSizeMb = allGroups.reduce((sum, group) => sum + group.deletedSizeMb, 0);
  const keeperCount = allGroups.filter((group) => group.keeper).length;
  const failedCount = allGroups.reduce((sum, group) => sum + group.failedCount, 0);
  const additionalKeptCount = allGroups.reduce((sum, group) => sum + group.additionalKeptCopies.length, 0);
  const unresolvedClusters = allGroups.filter((group) => !group.keeper).length;
  const partiallyCompletedClusters = allGroups.filter((group) => group.pendingCount > 0 && group.deletedCount > 0).length;

  return {
    groups: visibleGroups,
    allGroups,
    pendingGroups,
    historyGroups,
    summary: {
      pendingCount: safePreview.total_count ?? previewItems.length,
      pendingSizeMb: safePreview.total_size_mb ?? 0,
      autoSelectedCount: safePreview.auto_selected_count ?? 0,
      manualSelectedCount: safePreview.manual_selected_count ?? 0,
      deletedCount,
      deletedSizeMb: Number(deletedSizeMb.toFixed(2)),
      keeperCount,
      failedCount,
      additionalKeptCount,
      unresolvedClusters,
      partiallyCompletedClusters,
      visibleGroupCount: visibleGroups.length,
      pendingGroupCount: pendingGroups.length,
      historyGroupCount: historyGroups.length,
      allGroupCount: allGroups.length,
    },
    previewByFolderId,
  };
}
