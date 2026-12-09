// Run with the module directory containing the versions in the dossier.
import { createRequire } from 'node:module';
import { readFileSync, writeFileSync, readdirSync } from 'node:fs';
import { dirname, resolve } from 'node:path';
import { pathToFileURL, fileURLToPath } from 'node:url';
const base = dirname(fileURLToPath(import.meta.url));
const localRequire = createRequire(resolve(process.argv[2], '../package.json'));
const { JSDOM } = localRequire('jsdom');
globalThis.window = new JSDOM('<!doctype html>').window;
globalThis.document = window.document;
const { default: mermaid } = await import(pathToFileURL(localRequire.resolve('mermaid')));
const {renderMermaidSVG} = await import(pathToFileURL(resolve(process.argv[2], 'beautiful-mermaid/dist/index.js')));
const colors = {'--bg':'#ffffff','--fg':'#18282f','--_text':'#18282f','--_text-sec':'#324b58',
    '--_text-muted':'#324b58','--_text-faint':'#94a1ab','--_line':'#4a6675',
    '--_arrow':'#29424d','--_node-fill':'#e8eff4','--_node-stroke':'#355067',
    '--_group-fill':'#ffffff','--_group-hdr':'#edf3f6','--_inner-stroke':'#abbbbd','--_key-badge':'#dae1e4'};
for (const file of readdirSync(base).filter(f=>f.endsWith('.mmd'))) {
    const source = readFileSync(resolve(base,file),'utf8');
    await mermaid.parse(source);
    let svg = renderMermaidSVG(source,{bg:colors['--bg'],fg:colors['--fg'],font:'DejaVu Sans',
        padding:30,nodeSpacing:26,layerSpacing:29,line:colors['--_line'],border:colors['--_node-stroke']});
    svg = svg.replace(/<style>[\s\S]*?<\/style>/,'<style>text{font-family:DejaVu Sans,sans-serif}</style>');
    svg = svg.replace(/var\((--[\w-]+)\)/g, (_,key) => {
        if (!colors[key]) throw Error('Missing paint for '+key);
        return colors[key];
    });
    writeFileSync(resolve(base,file.replace('.mmd','.svg')),svg);
}
