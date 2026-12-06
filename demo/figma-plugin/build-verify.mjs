import { mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { resolve } from "node:path";
import { build } from "esbuild";

// Figma 커넥터(use_figma)는 pluginData 를 지원하지 않는다. 메타데이터 모듈만 메모리 구현으로 바꾸고
// 나머지는 플러그인과 같은 소스를 묶는다.
const memory = resolve("verify/meta-memory.ts");
mkdirSync("dist-verify", { recursive: true });
await build({
  entryPoints: ["verify/entry.ts"],
  outfile: "dist-verify/bundle.js",
  format: "iife",
  globalName: "__verify",
  target: "es2019",
  bundle: true,
  minify: true,
  loader: { ".json": "json" },
  logLevel: "warning",
  plugins: [
    {
      name: "meta-in-memory",
      setup(b) {
        b.onResolve({ filter: /^\.\/meta$/ }, () => ({ path: memory }));
      },
    },
  ],
});
const script = `${readFileSync("dist-verify/bundle.js", "utf8")}\nreturn await __verify.run();\n`;
writeFileSync("dist-verify/use-figma.js", script);
console.log(`built dist-verify/use-figma.js (${script.length} chars)`);
