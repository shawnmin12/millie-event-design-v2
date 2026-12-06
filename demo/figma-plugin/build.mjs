import { copyFileSync, mkdirSync } from "node:fs";
import { build } from "esbuild";

const coreOnly = process.argv.includes("--core");

if (coreOnly) {
  await build({
    entryPoints: ["src/core.ts"],
    outfile: "dist-test/core.mjs",
    format: "esm",
    target: "node20",
    bundle: true,
    logLevel: "warning",
  });
  console.log("built dist-test/core.mjs");
} else {
  mkdirSync("dist", { recursive: true });
  await build({
    entryPoints: ["src/code.ts"],
    outfile: "dist/code.js",
    format: "iife",
    target: "es2019",
    bundle: true,
    loader: { ".json": "json" },
    logLevel: "warning",
  });
  copyFileSync("src/ui.html", "dist/ui.html");
  console.log("built dist/code.js, dist/ui.html");
}
