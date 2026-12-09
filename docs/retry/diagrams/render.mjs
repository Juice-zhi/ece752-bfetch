// Run with the dependencies in README.md. Arguments are the source and SVG directories.
import { readFile, readdir, mkdir, writeFile } from "node:fs/promises";
import { join, basename } from "node:path";
import { JSDOM } from "jsdom";
import { renderMermaidSVG } from "beautiful-mermaid";

const [sourceDir, outputDir] = process.argv.slice(2);
if (!sourceDir || !outputDir) throw new Error("Usage: node render.mjs SOURCE_DIR SVG_DIR");
globalThis.window = new JSDOM("<!doctype html>").window;
globalThis.document = window.document;
const { default: mermaid } = await import("mermaid");
await mkdir(outputDir, { recursive: true });
for (const name of (await readdir(sourceDir)).filter(n => n.endsWith(".mmd")).sort()) {
  const source = await readFile(join(sourceDir, name), "utf8");
  await mermaid.parse(source);
  const svg = renderMermaidSVG(source, {
    bg: "#ffffff", fg: "#18282f", line: "#4a6675", accent: "#29424d",
    muted: "#324b58", border: "#355067", surface: "#e8eff4", font: "DejaVu Sans",
    padding: 24, nodeSpacing: 20, layerSpacing: 24
  });
  // Embed no remote font request. The SVG uses the viewer's installed sans-serif fonts.
  await writeFile(join(outputDir, basename(name, ".mmd") + ".svg"),
    svg.replace(/^[ \t]*@import[^\n]*\n/gm, ""));
  console.log(name);
}
