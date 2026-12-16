import { URL } from "node:url";
import { existsSync } from "node:fs";
import { createRequire } from "node:module";
import { describe, expect, it } from "vitest";

const require = createRequire(import.meta.url);
const builderConfig = require("./electron-builder.config.cjs");

describe("electron builder config", () => {
  it("packages the ML model where the backend config resolves it", () => {
    const model = builderConfig.extraResources.find(entry => entry.to.endsWith(".joblib"));
    expect(existsSync(new URL(model.from, import.meta.url))).toBe(true);
    expect(builderConfig.extraResources).toContainEqual({
      from: "../../similarity_model/models/lgbm_regressor_model.joblib",
      to: "backend-source/data/lgbm_regressor_model.joblib",
    });
  });
});
