'use strict';
const $ = id => document.getElementById(id);
let projects = [], current = null, weekly = null, page = 0, busy = false;
const PAGE_SIZE = 25;
const severityOrder = ['CRITICAL','HIGH','MEDIUM','LOW','INFO','UNKNOWN'];
function el(tag, text, cls) {
    const node = document.createElement(tag);
    if (text !== undefined) node.textContent = text;
    if (cls) node.className = cls;
    return node;
}
function status(text) { $('status').textContent = text; }
async function api(path, body) {
    const opts = { credentials: 'same-origin', cache: 'no-store', redirect: 'error', signal: AbortSignal.timeout(15000) };
    if (body !== undefined) Object.assign(opts, { method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify(body) });
    const response = await fetch(path, opts);
    const data = await response.json();
    if (!response.ok) throw Error(data.error || `HTTP ${response.status}`);
    return data;
}
function optionlist(target, items, empty) {
    target.replaceChildren();
    if (!items.length) target.append(new Option(empty,''));
    for (const [name, value] of items) target.append(new Option(name,value));
}
function metric(parent, value, label, cls) {
    const box = el('div',undefined,'metric');
    box.append(el('span',label),el('strong',value,cls)); parent.append(box);
}
function clearToken() { $('token').textContent=''; $('token').hidden=true; $('hide-token').hidden=true; }
function renderRows() {
    const query = $('search').value.trim().toLowerCase();
    const fs = (current?.findings || []).filter(f => (!$('filter').value || f.severity === $('filter').value) && (!$('module-filter').value || f.module === $('module-filter').value) && (!query || [f.rule,f.location,f.package,...f.cve,...f.cwe].join(' ').toLowerCase().includes(query)));
    fs.sort((a,b) => severityOrder.indexOf(a.severity)-severityOrder.indexOf(b.severity));
    const pages = Math.max(1, Math.ceil(fs.length/PAGE_SIZE)); page = Math.min(page,pages-1);
    const tbody = $('rows'); tbody.replaceChildren();
    for (const f of fs.slice(page*PAGE_SIZE,(page+1)*PAGE_SIZE)) {
        const row = el('tr'); row.append(el('td',f.severity,f.severity),el('td',`${f.module} / ${f.rule}`),el('td',f.location+(f.package?' · '+f.package:'')),el('td',[...f.cve,...f.cwe].join(', ')||'—'),el('td',f.fixed||'—')); tbody.append(row);
    }
    if (!tbody.children.length) {const row=el('tr');const cell=el('td',current?'Nenhum finding corresponde à seleção.':'Selecione uma execução para consultar os findings.');cell.colSpan=5;row.append(cell);tbody.append(row);}
    $('result-count').textContent=current?`${fs.length} de ${current.findings.length} findings nesta execução`:'Nenhuma execução selecionada';
    $('page-info').textContent=`Página ${page+1} de ${pages}`;
    $('prev').disabled=page===0; $('next').disabled=page+1>=pages;
}
function render() {
    const fs = current?.findings || []; const counts = Object.fromEntries(severityOrder.map(s=>[s,0]));
    for (const f of fs) counts[f.severity]++;
    const m=$('metrics'); m.replaceChildren();
    metric(m,current?fs.length:'—','Total de findings');
    for(const [k,label] of [['CRITICAL','Críticas'],['HIGH','Altas'],['MEDIUM','Médias'],['UNKNOWN','Não classificadas']]) metric(m,current?counts[k]:'—',label,k);
    const p = projects.find(p=>p.id===$('projects').value); const g=$('graph'); g.replaceChildren();
    for(const k of new Set([...(p?.required||[]),...(current?.completed||[])])) {
        const declared=current?.completed.includes(k); const row=el('div',undefined,'module-row');
        row.append(el('strong',k),el('span',declared?'Declarado':'Não informado','module-status'+(declared?' declared':'')),el('span',declared?`${fs.filter(f=>f.module===k).length} findings`:'—','module-count'));g.append(row);
    }
    if(!g.children.length)g.append(el('p','Crie um projeto para definir os módulos.','muted'));
    $('gate-state').textContent=current?(current.gate.decision==='BLOCK'?'Bloqueio indicado':'Sem bloqueantes detectados'):'Sem execução';
    $('gate-state').className='gate-state'+(current?.gate.decision==='BLOCK'?' CRITICAL':'');
    $('gate').textContent=current?`Limite ${current.gate.threshold} · ${current.gate.blocking} bloqueantes · ausentes: ${current.gate.missing.join(', ')||'nenhum'}`:'Importe um relatório para avaliar a política.';
    renderRows();
}
async function selectScan() { current=null;page=0;render();const id=$('scans').value; if(id)current=await api('/api/scans/'+encodeURIComponent(id));render(); }
async function selectProject() {
    clearToken();current=null;page=0;const p=projects.find(p=>p.id===$('projects').value);
    optionlist($('scans'),[],'Carregando…');$('policy').textContent=p?`Módulos obrigatórios: ${p.required.join(', ')} · Limite: ${p.threshold} · ID: ${p.id}`:'';render();
    const scans=p?await api('/api/scans?project='+encodeURIComponent(p.id)):[];
    optionlist($('scans'),scans.map(s=>[`${s.revision} · ${s.created.slice(0,10)} · ${s.gate.decision}`,s.id]),'Sem execuções'); await selectScan();
}
async function refresh() {
    const selected=$('projects').value;current=null;weekly=null;clearToken();$('weeklymetrics').replaceChildren();$('weeklydetail').textContent='';$('auditrows').replaceChildren();render();
    projects=await api('/api/projects');optionlist($('projects'),projects.map(p=>[p.name,p.id]),'Crie um projeto');if(projects.some(p=>p.id===selected))$('projects').value=selected;
    await selectProject();weekly=await api('/api/weekly');const w=$('weeklymetrics');w.replaceChildren();metric(w,weekly.scans,'Avaliações');metric(w,weekly.blocked_scans,'Bloqueios indicados');metric(w,weekly.projects_scanned,'Projetos avaliados');
    $('weeklydetail').textContent='Última avaliação por projeto: '+Object.entries(weekly.latest_findings_in_scanned_projects).map(([k,v])=>`${k} ${v}`).join(' · ');
    $('auditrows').replaceChildren(...(await api('/api/audit')).map(a=>{const row=el('div',undefined,'auditrow');row.append(el('span',a.created),el('strong',a.action),el('span',a.resource));return row;}));
    if(!$('auditrows').children.length)$('auditrows').append(el('p','Nenhum evento registrado.','muted'));
}
const controlled=['refresh','projects','scans','projectname','threshold','rotate','report','export'];
function setBusy(value) {
    busy=value;document.querySelector('main').setAttribute('aria-busy',String(value));
    for(const id of controlled)$(id).disabled=value;
    for(const form of document.querySelectorAll('form'))for(const button of form.querySelectorAll('button'))button.disabled=value;
    if(!value){$('rotate').disabled=!$('projects').value;$('export').disabled=!weekly;}
}
function run(fn) { return async event=>{event?.preventDefault();if(busy)return;setBusy(true);status('');try{await fn();}catch(err){status(`Não foi possível concluir: ${err.message}`);}finally{setBusy(false);}}; }
$('refresh').onclick=run(refresh);$('projects').onchange=run(selectProject);$('scans').onchange=run(selectScan);
for(const id of ['filter','module-filter','search'])$(id).addEventListener(id==='search'?'input':'change',()=>{page=0;renderRows();});
$('prev').onclick=()=>{page=Math.max(0,page-1);renderRows();};$('next').onclick=()=>{page++;renderRows();};
$('newproject').onsubmit=run(async()=>{const d=await api('/api/projects',{name:$('projectname').value,threshold:$('threshold').value});$('projectname').value='';await refresh();$('projects').value=d.id;await selectProject();status('Projeto criado.');});
$('upload').onsubmit=run(async()=>{const pid=$('projects').value;if(!pid)throw Error('Crie um projeto primeiro.');const file=$('report').files[0];if(!file||file.size>2000000)throw Error('Selecione um arquivo de até 2 MB.');const d=JSON.parse(await file.text());if(!d||typeof d!=='object'||Array.isArray(d))throw Error('Bundle inválido.');d.project=pid;const r=await api('/api/scans',d);$('report').value='';await refresh();status(`Importação concluída: ${r.count} findings. Resultado não atestado.`);});
$('rotate').onclick=run(async()=>{if(!$('projects').value)return;if(!confirm('Gerar novo token? A credencial anterior será invalidada.'))return;clearToken();const result=await api('/api/projects/'+encodeURIComponent($('projects').value)+'/token',{});$('token').textContent=result.token;$('token').hidden=false;$('hide-token').hidden=false;status('Token criado. Guarde-o em local seguro.');});
$('hide-token').onclick=clearToken;
$('export').onclick=()=>{if(!weekly)return;const u=URL.createObjectURL(new Blob([JSON.stringify(weekly,null,2)],{type:'application/json'}));const a=el('a');a.href=u;a.download='weekly-review.json';a.click();setTimeout(()=>URL.revokeObjectURL(u),1000);};
for(const link of document.querySelectorAll('nav a'))link.addEventListener('click',()=>{for(const other of document.querySelectorAll('nav a'))other.removeAttribute('aria-current');link.setAttribute('aria-current','page');});
run(refresh)();
