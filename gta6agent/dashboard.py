"""Agente Reporter: genera un dashboard HTML autocontenido."""
import json
from datetime import datetime
from pathlib import Path

TEMPLATE = r"""<!doctype html>
<html lang="es"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>GTA 6 · Radar viral</title>
<style>
:root{--bg:#f6f5f2;--card:#fff;--ink:#16161a;--muted:#6b6b76;--line:#e4e2dc;--acc:#e8466b;--acc2:#7b4dff;--chip:#f0eee8}
@media (prefers-color-scheme:dark){:root{--bg:#0f0f13;--card:#18181f;--ink:#ecebf2;--muted:#9a99a8;--line:#2a2a35;--acc:#ff5c85;--acc2:#a585ff;--chip:#23232d}}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);font:15px/1.5 system-ui,-apple-system,Segoe UI,Roboto,sans-serif}
header{padding:28px 20px 8px;max-width:1200px;margin:auto}h1{margin:0;font-size:28px;letter-spacing:-.02em}
h1 span{background:linear-gradient(90deg,var(--acc),var(--acc2));-webkit-background-clip:text;color:transparent}
.sub{color:var(--muted);margin-top:4px}main{max-width:1200px;margin:auto;padding:0 20px 60px}
.kpis{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:12px;margin:18px 0}
.kpi{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:14px}.kpi b{display:block;font-size:22px}.kpi small{color:var(--muted)}
nav{display:flex;gap:8px;margin:10px 0 18px;flex-wrap:wrap}nav button{border:1px solid var(--line);background:var(--card);color:var(--ink);padding:8px 14px;border-radius:999px;cursor:pointer;font:inherit}
nav button.on{background:var(--ink);color:var(--bg);border-color:var(--ink)}
.grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(330px,1fr));gap:14px}
.card{background:var(--card);border:1px solid var(--line);border-radius:16px;padding:16px}
.card h3{margin:0 0 6px;font-size:17px}.chips{display:flex;gap:6px;flex-wrap:wrap;margin:6px 0}
.chip{background:var(--chip);border-radius:999px;padding:2px 10px;font-size:12px;color:var(--muted)}
.chip.hot{background:var(--acc);color:#fff}.hook{border-left:3px solid var(--acc);padding:6px 10px;margin:8px 0;background:var(--chip);border-radius:0 8px 8px 0}
ol,ul{padding-left:18px;margin:6px 0}.muted{color:var(--muted)}a{color:var(--acc2)}
table{width:100%;border-collapse:collapse;background:var(--card);border-radius:14px;overflow:hidden}
th,td{padding:8px 10px;border-bottom:1px solid var(--line);text-align:left;vertical-align:top;font-size:14px}
th{font-size:12px;text-transform:uppercase;color:var(--muted);letter-spacing:.04em}
td img{width:54px;height:96px;object-fit:cover;border-radius:6px;background:var(--chip)}
.tablewrap{overflow-x:auto}.section{display:none}.section.on{display:block}
details{margin-top:6px}summary{cursor:pointer;color:var(--muted)}
.pill{font-weight:600}.copy{float:right;border:0;background:none;color:var(--muted);cursor:pointer}
</style></head><body>
<header><h1><span>GTA 6</span> · Radar viral</h1><div class="sub" id="sub"></div></header>
<main>
<div class="kpis" id="kpis"></div>
<div class="card" id="resumen"></div>
<nav id="tabs"><button data-t="ideas" class="on">Ideas para ti</button><button data-t="patrones">Patrones</button><button data-t="virales">Virales analizados</button></nav>
<section class="section on" id="ideas"><div class="grid" id="ideasGrid"></div></section>
<section class="section" id="patrones"><div class="grid" id="patGrid"></div></section>
<section class="section" id="virales"><nav id="pf"></nav><div class="tablewrap"><table><thead><tr><th></th><th>Video</th><th>Score</th><th>Vistas</th><th>Vistas/h</th><th>Formato · Hook</th><th>Por qué funcionó</th></tr></thead><tbody id="vt"></tbody></table></div></section>
</main>
<script id="data" type="application/json">__DATA__</script>
<script>
const D=JSON.parse(document.getElementById('data').textContent);const S=D.strategy||{};
const el=(t,c,txt)=>{const e=document.createElement(t);if(c)e.className=c;if(txt!=null)e.textContent=txt;return e};
const fmt=n=>n>=1e6?(n/1e6).toFixed(1)+'M':n>=1e3?(n/1e3).toFixed(0)+'K':String(Math.round(n||0));
document.getElementById('sub').textContent=`Actualizado ${D.generated} · ${D.videos.length} virales analizados de ${D.total_scouted} encontrados`;
const k=document.getElementById('kpis');const st=S._stats||{};
[[D.total_scouted,'videos encontrados'],[D.videos.length,'analizados a fondo'],[fmt(D.videos.reduce((a,v)=>a+v.views,0)),'vistas totales (top)'],[(st.duracion_mediana_s||'–')+'s','duración mediana'],[(S.ideas||[]).length,'ideas generadas']].forEach(([b,s])=>{const c=el('div','kpi');c.append(el('b',null,b),el('small',null,s));k.append(c)});
const r=document.getElementById('resumen');r.append(el('h3',null,'Qué está funcionando ahora'),el('p',null,S.resumen_ejecutivo||'—'));
if(S.duracion_recomendada)r.append(el('p','muted','Duración recomendada: '+S.duracion_recomendada));
// ideas
const ig=document.getElementById('ideasGrid');
(S.ideas||[]).forEach(i=>{const c=el('div','card');const cp=el('button','copy','copiar');cp.onclick=()=>navigator.clipboard.writeText([i.titulo,'HOOK: '+(i.hook_texto_pantalla||''),'VOZ: '+(i.hook_voz||''),...(i.guion||[]),'CAPTION: '+(i.caption||''),(i.hashtags||[]).map(h=>'#'+h.replace(/^#/,'')).join(' ')].join('\n'));c.append(cp,el('h3',null,i.titulo));
const ch=el('div','chips');[i.potencial==='alto'?['🔥 potencial alto','chip hot']:null,[i.idioma?.toUpperCase(),'chip'],[i.plataforma,'chip'],[i.formato,'chip'],['esfuerzo '+i.esfuerzo,'chip'],[i.duracion_s?i.duracion_s+'s':null,'chip']].filter(x=>x&&x[0]).forEach(([t,cl])=>ch.append(el('span',cl,t)));c.append(ch);
const h=el('div','hook');h.append(el('div','pill','Texto en pantalla: '+(i.hook_texto_pantalla||'—')),el('div',null,'Voz: '+(i.hook_voz||'—')));c.append(h);
const ol=el('ol');(i.guion||[]).forEach(g=>ol.append(el('li',null,g)));c.append(ol);
const d=el('details');d.append(el('summary',null,'Material, caption y referencias'),el('p',null,'🎬 '+(i.material_necesario||'')),el('p',null,'✍️ '+(i.caption||'')),el('p','muted',(i.hashtags||[]).map(h=>'#'+h.replace(/^#/,'')).join(' ')));
(i.inspirado_en||[]).forEach(u=>{const a=el('a',null,u);a.href=u;a.target='_blank';d.append(a,el('br'))});c.append(d);ig.append(c)});
// patrones
const pg=document.getElementById('patGrid');
const box=(title,items,render)=>{if(!items||!items.length)return;const c=el('div','card');c.append(el('h3',null,title));const u=el('ul');items.forEach(x=>u.append(render(x)));c.append(u);pg.append(c)};
box('Patrones detectados',S.patrones,p=>{const li=el('li');li.append(el('b',null,p.patron+' '),el('span','muted','('+(p.evidencia||'')+') '),el('div',null,'→ '+(p.como_aplicarlo||'')));return li});
box('Hooks ganadores',S.hooks_ganadores,h=>{const li=el('li');li.append(el('b',null,h.plantilla),el('div',null,'🇪🇸 '+(h.ejemplo_es||'')),el('div',null,'🇺🇸 '+(h.ejemplo_en||'')));return li});
box('Formatos que más rinden',S.formatos_ranking,f=>{const li=el('li');li.append(el('b',null,f.formato+' '),el('span','muted','· '+(f.plataforma_ideal||'')),el('div',null,f.por_que||''));return li});
box('Oportunidades',S.oportunidades,o=>el('li',null,o));
box('Evitar',S.evitar,o=>el('li',null,o));
const hs=S.hashtags_recomendados||{};box('Hashtags recomendados',[['ES',hs.es||[]],['EN',hs.en||[]]],([l,a])=>el('li',null,l+': '+a.map(h=>'#'+h.replace(/^#/,'')).join(' ')));
if(st.formatos)box('Distribución (datos)',[['Formatos',st.formatos],['Tipos de hook',st.tipos_hook],['Idiomas',st.idiomas],['Plataformas',st.por_plataforma]],([l,o])=>el('li',null,l+': '+Object.entries(o||{}).map(([a,b])=>a+' '+b).join(' · ')));
// virales
const vt=document.getElementById('vt');const pf=document.getElementById('pf');let cur='todas';
function drawV(){vt.innerHTML='';D.videos.filter(v=>cur==='todas'||v.platform===cur).forEach(v=>{const a=v.analysis||{};const tr=el('tr');const t1=el('td');if(v.thumbnail){const im=el('img');im.src=v.thumbnail;im.loading='lazy';im.referrerPolicy='no-referrer';im.onerror=()=>im.remove();t1.append(im)}
const t2=el('td');const l=el('a',null,'@'+(v.author||'?'));l.href=v.url;l.target='_blank';t2.append(el('span','chip',v.platform),el('br'),l,el('div','muted',(v.caption||'').slice(0,90)));
const t6=el('td');t6.append(el('b',null,a.formato||''),el('div','hook',a.hook_texto||''),el('div','muted',a.hook_tipo||''));
const t7=el('td');const u=el('ul');(a.por_que_funciono||[]).forEach(x=>u.append(el('li',null,x)));t7.append(u);if(a.plantilla_replicable)t7.append(el('div','muted','Plantilla: '+a.plantilla_replicable));
tr.append(t1,t2,el('td','pill',v.score),el('td',null,fmt(v.views)),el('td',null,fmt(v.views_per_hour)),t6,t7);vt.append(tr)})}
['todas',...new Set(D.videos.map(v=>v.platform))].forEach(p=>{const b=el('button',p==='todas'?'on':'',p);b.onclick=()=>{cur=p;pf.querySelectorAll('button').forEach(x=>x.classList.toggle('on',x===b));drawV()};pf.append(b)});drawV();
document.querySelectorAll('#tabs button').forEach(b=>b.onclick=()=>{document.querySelectorAll('#tabs button').forEach(x=>x.classList.toggle('on',x===b));document.querySelectorAll('.section').forEach(s=>s.classList.toggle('on',s.id===b.dataset.t))});
</script></body></html>"""


def build_dashboard(videos, analyses: dict, strategy: dict, total_scouted: int, out_dir: Path) -> Path:
    out_dir.mkdir(parents=True, exist_ok=True)
    payload = {
        "generated": datetime.now().strftime("%d/%m/%Y %H:%M"),
        "total_scouted": total_scouted,
        "strategy": strategy or {},
        "videos": [{**v.to_dict(), "analysis": analyses.get(v.key, {})} for v in videos],
    }
    data = json.dumps(payload, ensure_ascii=False).replace("</", "<\\/")
    html = TEMPLATE.replace("__DATA__", data)
    stamp = datetime.now().strftime("%Y-%m-%d_%H%M")
    latest = out_dir / "dashboard.html"
    latest.write_text(html, encoding="utf-8")
    (out_dir / f"dashboard_{stamp}.html").write_text(html, encoding="utf-8")
    return latest
