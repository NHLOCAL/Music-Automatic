import { expect, it } from "vitest";
import { buildDeletionWorkflowModel, getRepresentativeClusterPair } from "./utils";

it("preserves preferred scope, hash and ID tie breakers without reordering pairs", () => {
  const pair = (pair_id, folder1_id, final_score, is_identical_by_hash) =>
    ({ pair_id, folder1_id, folder2_id: "other", final_score, is_identical_by_hash });
  const pairs = Object.freeze([
    pair("x", "outside", 60, false),
    pair("a", "keeper", 90, false),
    pair("c", "keeper", 90, true),
    pair("b", "keeper", 90, true),
  ]);
  expect(getRepresentativeClusterPair({ pairs }, "keeper")).toBe(pairs[3]);
  expect(getRepresentativeClusterPair({ pairs }, "missing")).toBe(pairs[0]);
  expect(getRepresentativeClusterPair({ pairs }, "other")).toBe(pairs[0]);
  expect(getRepresentativeClusterPair({ pairs: [] })).toBeNull();
});

it("retains preview order and skips missing albums", () => {
  const albums = ["a", "b", "c"].map((folder_id) => ({ folder_id, total_size_mb: 5 }));
  const items = ["c", "gone", "b"].map((folder_id) => ({ cluster_id: "x", folder_id }));
  const model = buildDeletionWorkflowModel([{ cluster_id: "x", albums }], { items }, { x: "a" });
  expect(model.groups[0].pending.map((album) => album.folder_id)).toEqual(["c", "b"]);
  expect(model.groups[0].keeper).toBe(albums[0]);
});
