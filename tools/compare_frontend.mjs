// node tools/compare_frontend.mjs /path/to/clean/baseline
import assert from "node:assert/strict";
import { performance } from "node:perf_hooks";
import { resolve } from "node:path";
import { pathToFileURL } from "node:url";
import * as updated from "../album_deduplicator/frontend/src/utils.js";

if (!process.argv[2]) throw new Error("Specify a baseline checkout");
const original = await import(pathToFileURL(resolve(process.argv[2], "album_deduplicator/frontend/src/utils.js")));

let seed = 1234;
function random() {
  seed = (1664525 * seed + 1013904223) >>> 0;
  return seed / 2 ** 32;
}

function pairs(count) {
  return Array.from({ length: count }, (_, i) => ({
    pair_id: "pair" + i,
    folder1_id: "f" + Math.floor(random() * 200),
    folder2_id: "f" + Math.floor(random() * 200),
    final_score: Math.floor(60 + 40 * random()),
    is_identical_by_hash: random() > 0.8,
  }));
}

for (let i = 0; i < 500; i++) {
  const sample = { pairs: pairs(i) };
  const keeper = i % 2 ? "f" + (i % 200) : null;
  assert.equal(original.getRepresentativeClusterPair(sample, keeper),
    updated.getRepresentativeClusterPair(sample, keeper));
}

function measure(name, run) {
  assert.deepEqual(run(original), run(updated));
  const times = [[], []];
  for (let i = 0; i < 9; i++) {
    for (const index of [i % 2, 1 - i % 2]) {
      const impl = index ? updated : original;
      const start = performance.now();
      run(impl);
      times[index].push(performance.now() - start);
    }
  }
  const [before, after] = times.map((samples) => samples.sort((a, b) => a - b)[4]);
  console.log(name, before.toFixed(3), "ms ->", after.toFixed(3), "ms", (before / after).toFixed(2) + "x");
}

const cluster = { pairs: pairs(30000) };
const albums = Array.from({ length: 5000 }, (_, i) => ({ folder_id: "f" + i, total_size_mb: 10, name: "a" + i }));
const preview = { items: albums.slice(1).map((album) => ({ ...album, cluster_id: "c" })) };
measure("Representative pair", (impl) => impl.getRepresentativeClusterPair(cluster));
measure("Preview", (impl) => impl.buildDeletionWorkflowModel([{ cluster_id: "c", albums }], preview, { c: "f0" }));
