// Install dependencies in a disposable npm project, copy this script there and pass the figure directory.
import {readFile, readdir, writeFile} from 'node:fs/promises';
import {join} from 'node:path';
import {JSDOM} from 'jsdom';
import {renderMermaidSVG} from 'beautiful-mermaid';
globalThis.window=new JSDOM('<!DOCTYPE html>').window;
globalThis.document=window.document;
const {default: mermaid}=await import('mermaid');
const dir=process.argv[2];
const colors={'_inner-stroke':'#d0d6d9',bg:'#ffffff','_text-sec':'#324b58',_text:'#18282f',_arrow:'#29424d',_line:'#4a6675','_node-fill':'#e8eff4','_node-stroke':'#355067'};
for (const f of (await readdir(dir)).filter(f=>f.endsWith('.mmd'))) {
  const s=await readFile(join(dir,f),'utf8');
  await mermaid.parse(s);
  let svg=renderMermaidSVG(s,{bg:'#ffffff',fg:colors._text,line:colors._line,accent:colors._arrow,muted:'#324b58',border:colors['_node-stroke'],surface:colors['_node-fill'],font:'DejaVu Sans',padding:28,nodeSpacing:26,layerSpacing:30});
  svg=svg.replace(/<style>[\s\S]*?<\/style>/,"<style>text {font-family:'DejaVu Sans',sans-serif;}</style>");
  svg=svg.replace(/style="--bg:[^"]*"/,'style="background:#fff"');
  svg=svg.replace(/var\(--([a-z_-]+)\)/g,(_,name)=>{
    if (!(name in colors)) throw new Error('Unresolved color '+name);
    return colors[name];
  });
  await writeFile(join(dir,f.replace('.mmd','.svg')),svg);
}
