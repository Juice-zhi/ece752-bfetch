// See the README for the rendering command and tool versions.
import {readFileSync, writeFileSync} from 'node:fs';
import {execFileSync} from 'node:child_process';
import {renderMermaidSVG} from 'beautiful-mermaid';
const colors = {
    '--bg':'white','--_arrow':'#29424d','--_line':'#4a6675','--_node-fill':'#e8eff4',
    '--_node-stroke':'#355067','--_inner-stroke':'#c5cfd3','--_text':'#18282f',
    '--_text-sec':'#324b58',
};
for (const name of ['lineage','reader','branch']) {
    const source = readFileSync(name+'.mmd','utf8');
    let svg = renderMermaidSVG(source,{bg:'#ffffff',fg:'#18282f',line:'#4a6675',
        accent:'#29424d',muted:'#324b58',border:'#355067',surface:'#e8eff4',
        font:'DejaVu Sans',padding:24,nodeSpacing:20,layerSpacing:24});
    svg = svg.replace(/<style>[\s\S]*?<\/style>/, "<style>text { font-family: 'DejaVu Sans', sans-serif; }</style>");
    for (const [key,color] of Object.entries(colors)) svg=svg.replaceAll('var('+key+')',color);
    svg = svg.replaceAll('font-size="13"','font-size="11.5"').replaceAll('font-size="11"','font-size="9.5"');
    if (svg.includes('var(')) throw Error('Unexpected paint variable');
    writeFileSync(name+'.svg',svg);
}
execFileSync('wavedrom-cli',['-i','issue.json','-s','issue.svg']);
