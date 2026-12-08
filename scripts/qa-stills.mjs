#!/usr/bin/env node
/**
 * Batch-render Remotion stills with a single bundle.
 *
 * Usage:
 *   node qa-stills.mjs <projectRoot> <compositionId> <outDir> <frame...> [options]
 *
 * Example:
 *   node qa-stills.mjs . ExplainerFull out/qa 60 430 1180 1480
 *
 * Options:
 *   --entry=src/index.ts        Remotion entry (default: src/index.ts)
 *   --browser=/path/to/chrome   Browser executable (default: $BROWSER_EXECUTABLE or macOS Chrome)
 *   --concurrency=2             Parallel still renders (default: 2)
 *
 * Why: `remotion still` rebundles on every invocation (~10s each). Bundling
 * once and calling the renderer directly renders dozens of stills in seconds.
 */
import { createRequire } from "node:module";
import fs from "node:fs";
import path from "node:path";

const args = process.argv.slice(2);
const positional = args.filter((a) => !a.startsWith("--"));
const options = new Map(
  args.filter((a) => a.startsWith("--")).map((a) => {
    const i = a.indexOf("=");
    return i === -1 ? [a.slice(2), "true"] : [a.slice(2, i), a.slice(i + 1)];
  }),
);

if (positional.length < 4) {
  console.error("Usage: node qa-stills.mjs <projectRoot> <compositionId> <outDir> <frame...>");
  process.exit(1);
}

const [rootArg, compositionId, outDirArg, ...frameArgs] = positional;
const root = path.resolve(rootArg);
const outDir = path.resolve(root, outDirArg);
const frames = frameArgs.map(Number).filter((n) => Number.isFinite(n));
if (frames.length === 0) {
  console.error("No valid frames given.");
  process.exit(1);
}

const entry = path.resolve(root, options.get("entry") ?? "src/index.ts");
const publicDir = path.join(root, "public");
const concurrency = Math.max(1, Number(options.get("concurrency") ?? 2));

function defaultBrowser() {
  if (process.env.BROWSER_EXECUTABLE) return process.env.BROWSER_EXECUTABLE;
  const chrome = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome";
  return fs.existsSync(chrome) ? chrome : undefined;
}
const browserExecutable = options.get("browser") ?? defaultBrowser();

function loadRemotion() {
  const require = createRequire(path.join(root, "package.json"));
  try {
    return {
      bundle: require("@remotion/bundler").bundle,
      renderStill: require("@remotion/renderer").renderStill,
      selectComposition: require("@remotion/renderer").selectComposition,
    };
  } catch {
    // pnpm: packages live in node_modules/.pnpm, not necessarily symlinked at root.
    const pnpmDir = path.join(root, "node_modules", ".pnpm");
    if (!fs.existsSync(pnpmDir)) throw new Error(`Cannot resolve @remotion packages from ${root}`);
    const find = (prefix) => {
      const dir = fs.readdirSync(pnpmDir).find((d) => d.startsWith(prefix));
      if (!dir) throw new Error(`Cannot find ${prefix} in ${pnpmDir}`);
      return path.join(pnpmDir, dir, "node_modules");
    };
    const bundlerDir = find("@remotion+bundler@");
    const rendererDir = find("@remotion+renderer@");
    const bundler = require(path.join(bundlerDir, "@remotion/bundler"));
    const renderer = require(path.join(rendererDir, "@remotion/renderer"));
    return {
      bundle: bundler.bundle,
      renderStill: renderer.renderStill,
      selectComposition: renderer.selectComposition,
    };
  }
}

const { bundle, renderStill, selectComposition } = loadRemotion();
fs.mkdirSync(outDir, { recursive: true });

console.log(`Bundling ${entry} ...`);
const serveUrl = await bundle({
  entryPoint: entry,
  publicDir: fs.existsSync(publicDir) ? publicDir : undefined,
  onProgress: () => {},
});

const composition = await selectComposition({
  serveUrl,
  id: compositionId,
  browserExecutable,
});
console.log(`Composition ${composition.id}: ${composition.width}x${composition.height}, ${composition.durationInFrames} frames`);

const queue = [...frames];
let done = 0;
const workers = Array.from({ length: Math.min(concurrency, queue.length) }, async () => {
  while (queue.length) {
    const frame = queue.shift();
    const output = path.join(outDir, `qa-${frame}.png`);
    await renderStill({
      composition,
      serveUrl,
      output,
      frame,
      imageFormat: "png",
      browserExecutable,
      overwrite: true,
    });
    done += 1;
    console.log(`[${done}/${frames.length}] frame ${frame} -> ${output}`);
  }
});
await Promise.all(workers);
console.log("Done.");
