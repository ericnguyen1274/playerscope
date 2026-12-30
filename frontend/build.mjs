import { createRequire } from "node:module";
import { copyFileSync, mkdirSync } from "node:fs";

const { build } = createRequire(import.meta.url)("esbuild");
mkdirSync("dist", { recursive: true });
await build({
  entryPoints: ["src/main.tsx", "src/styles.css"],
  outdir: "dist",
  bundle: true,
  nodePaths: process.env.NODE_PATH ? [process.env.NODE_PATH] : [],
  minify: true,
  jsx: "automatic",
  define: { "process.env.NODE_ENV": '"production"' },
});
copyFileSync("src/index.html", "dist/index.html");
