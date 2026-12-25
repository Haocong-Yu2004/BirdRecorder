// Run the real packaged executable with a copied database and inspect its WebView2.
// Requires Node.js 22+; no browser automation packages are needed.
import { spawn, spawnSync } from 'node:child_process';
import { createHash } from 'node:crypto';
import { copyFile, mkdir, mkdtemp, readFile, writeFile } from 'node:fs/promises';
import { createServer } from 'node:net';
import { tmpdir } from 'node:os';
import path from 'node:path';
import { setTimeout as delay } from 'node:timers/promises';

const root = path.resolve(import.meta.dirname, '..');
const reproduceOnly = process.argv.includes('--reproduce-only');
const verifyUnified = process.argv.includes('--unified');
const verifyMerged = process.argv.includes('--merged') || verifyUnified;
const verifyAviList = process.argv.includes('--avilist') || verifyMerged;
const executableSource = process.argv.find(arg => arg.startsWith('--exe='))?.slice(6) || 'dist/BirdRecorderWeb.exe';
const output = path.join(root, 'docs', reproduceOnly ? 'WEB-DESKTOP-BEFORE.json' : verifyUnified ? 'UNIFIED-CATALOGUE-VERIFICATION-2026-11-03.json' : verifyMerged ? 'MERGED-CATALOGUE-VERIFICATION-2026-11-03.json' : verifyAviList ? 'AVILIST-VERIFICATION-2026-10-28.json' : process.argv.includes('--badges') ? 'SPECIES-BADGES-VERIFICATION.json' : process.argv.includes('--profile') ? 'SPECIES-PROFILE-VERIFICATION.json' : 'WEB-DESKTOP-VERIFICATION.json');
const originalFiles = ['bird_records.db', 'dist/bird_records.db', 'dist/BirdRecorder.exe'];
const sha256 = async (file) => createHash('sha256').update(await readFile(file)).digest('hex');
const hashOrMissing = async (file) => { try { return await sha256(file); } catch (error) { if (error.code === 'ENOENT') return null; throw error; } };
const before = Object.fromEntries(await Promise.all(originalFiles.map(async (file) => [file, await hashOrMissing(path.join(root, file))])));
const temporary = await mkdtemp(path.join(tmpdir(), 'BirdRecorder-packaged-'));
const executable = path.join(temporary, 'BirdRecorderWeb.exe');
await copyFile(path.resolve(root, executableSource), executable);
await copyFile(path.join(root, 'dist/bird_records.db'), path.join(temporary, 'bird_records.db'));
await mkdir(path.join(temporary, 'localappdata'));
const server = createServer();
await new Promise((resolve) => server.listen(0, '127.0.0.1', resolve));
const port = server.address().port;
await new Promise((resolve) => server.close(resolve));
const report = { started: new Date().toISOString(), executableSha256: await sha256(executable), temporary, steps: [], consoleErrors: [] };
const child = spawn(executable, [], {
  cwd: temporary, windowsHide: true, stdio: 'ignore',
  env: { ...process.env, LOCALAPPDATA: path.join(temporary, 'localappdata'),
    WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS: `--remote-debugging-port=${port} --remote-debugging-address=127.0.0.1` },
});
let ws;
let commandId = 0;
const pending = new Map();
function check(condition, message) { if (!condition) throw new Error(message); }
function cdp(method, params = {}) {
  return new Promise((resolve, reject) => {
    const id = ++commandId;
    const timer = setTimeout(() => { pending.delete(id); reject(new Error(`CDP timeout: ${method}`)); }, 20000);
    pending.set(id, { resolve, reject, timer });
    ws.send(JSON.stringify({ id, method, params }));
  });
}
async function evaluate(expression) {
  const result = await cdp('Runtime.evaluate', { expression, awaitPromise: true, returnByValue: true });
  if (result.exceptionDetails) throw new Error(JSON.stringify(result.exceptionDetails));
  return result.result.value;
}
async function waitFor(expression, label, timeout = 15000) {
  const deadline = Date.now() + timeout;
  do {
    if (await evaluate(expression)) { report.steps.push({ label, ok: true }); return; }
    await delay(150);
  } while (Date.now() < deadline);
  throw new Error(`Timed out: ${label}; ` + await evaluate('JSON.stringify({label:document.querySelector("#records-count-label")?.textContent,toast:document.querySelector("#toast-region")?.textContent,form:document.querySelector("#form-message")?.textContent,profile:document.querySelector("#profile-dialog")?.open,record:document.querySelector("#record-dialog")?.open,active:document.activeElement?.outerHTML,focus:document.hasFocus()})'));
}
const click = (selector) => evaluate(`document.querySelector(${JSON.stringify(selector)}).click()`);
const fill = (selector, value) => evaluate(`(()=>{const input=document.querySelector(${JSON.stringify(selector)});input.value=${JSON.stringify(value)};input.dispatchEvent(new Event('input',{bubbles:true}));})()`);
async function screenshot(name) {
  const captured = await cdp('Page.captureScreenshot', { format: 'png' });
  const target = path.join(root, 'docs/images', name);
  await mkdir(path.dirname(target), { recursive: true });
  await writeFile(target, Buffer.from(captured.data, 'base64'));
  report.steps.push({ label: 'screenshot', path: target });
}
try {
  let target;
  const deadline = Date.now() + 45000;
  while (Date.now() < deadline) {
    try {
      const targets = await (await fetch(`http://127.0.0.1:${port}/json/list`)).json();
      target = targets.find((item) => item.type === 'page' && item.url.includes('index.html'));
      if (target) break;
    } catch { /* Wait for PyInstaller extraction and the WebView2 process. */ }
    check(child.exitCode === null, `Executable exited early: ${child.exitCode}`);
    await delay(250);
  }
  check(target, 'No packaged WebView2 page became available');
  ws = new WebSocket(target.webSocketDebuggerUrl);
  await new Promise((resolve, reject) => { ws.addEventListener('open', resolve, { once: true }); ws.addEventListener('error', reject, { once: true }); });
  ws.addEventListener('message', ({ data }) => {
    const message = JSON.parse(data);
    if (message.id && pending.has(message.id)) {
      const entry = pending.get(message.id); pending.delete(message.id); clearTimeout(entry.timer);
      if (message.error) entry.reject(new Error(JSON.stringify(message.error))); else entry.resolve(message.result);
    } else if (message.method === 'Runtime.exceptionThrown' || (message.method === 'Log.entryAdded' && message.params.entry.level === 'error')) {
      report.consoleErrors.push(message);
    }
  });
  await cdp('Runtime.enable'); await cdp('Page.enable'); await cdp('Log.enable');
  await waitFor('typeof window.pywebview?.api?.list_records === "function"', 'Cold launch Python bridge ready');
  await waitFor('/共 \\d+ 条记录/.test(document.querySelector("#records-count-label")?.textContent)', 'Cold launch record list automatically loaded');
  // Reload after installing error observers so startup module failures are captured.
  await cdp('Page.reload', { ignoreCache: true });
  await waitFor('typeof window.pywebview?.api?.list_records === "function"', 'Python bridge ready');
  await waitFor('/共 \\d+ 条记录/.test(document.querySelector("#records-count-label")?.textContent)', 'Record list automatically loaded');
  const initial = await evaluate('window.pywebview.api.list_records()');
  check(initial.ok, JSON.stringify(initial));
  const count = initial.data.total_records;
  check(await evaluate('document.querySelectorAll("#records-body tr").length') === count, 'Rendered rows differ from database count');
  report.recordCount = count;
  const id = initial.data.records[0]?.id;
  if (reproduceOnly) {
    const read = await evaluate(`window.pywebview.api.get_record(${id})`);
    const resolve = await evaluate('window.pywebview.api.resolve_species("白鹭", "2026-10-02")');
    report.steps.push({ label: 'get_record', result: read }, { label: 'resolve_species', result: resolve });
    check(!read.ok && !resolve.ok, 'Expected previous executable failures were not reproduced');
    report.ok = true;
  } else {
    const overview = await evaluate('({labels:[...document.querySelectorAll(".summary-copy small")].map(n=>n.textContent),species:document.querySelector("#summary-species").textContent,lastDate:document.querySelector("#summary-last-date")?.textContent,days:document.querySelector("#summary-days")?.textContent})');
    check(JSON.stringify(overview.labels) === JSON.stringify(['记录鸟种数', '最后一次观鸟时间', '观鸟总天数']), 'Overview card labels do not match requested layout');
    check(overview.species === Number(initial.data.total_species).toLocaleString('zh-CN'), 'Overview species count mismatch');
    check(overview.lastDate === initial.data.summary.last_observation_date, 'Latest observation date mismatch');
    check(overview.days === Number(initial.data.summary.watching_days).toLocaleString('zh-CN'), 'Calendar span mismatch');
    report.overview = { ...overview, firstDate: initial.data.summary.first_observation_date };
    const initialProfile = await evaluate('window.pywebview.api.get_species_profile("白鹭")');
    check(initialProfile.ok, 'Initial White Egret dossier missing');
    if (verifyAviList) {
      for (const query of ['灰颈鸵鸟', 'Somali Ostrich', 'Struthio molybdophanes']) {
        const suggestions = await evaluate(`window.pywebview.api.suggest_species(${JSON.stringify(query)})`);
        check(suggestions.ok && suggestions.data.names[0] === '灰颈鸵鸟' && suggestions.data.source.includes('AviList'), `AviList multilingual lookup failed: ${query}`);
      }
      const resolved = await evaluate('window.pywebview.api.resolve_species("Little Egret","2026-10-28")');
      check(resolved.ok && resolved.data.species.species_name === '白鹭' && resolved.data.species.english_name === 'Little Egret' && resolved.data.species.iucn_status === 'LC' && !resolved.data.warning, 'IUCN was not supplemented from the matching Chinese catalogue species');
      report.steps.push({ label: 'Merged catalogue supports multilingual search and complementary IUCN fields', ok: true });
    }
    if (verifyUnified) {
      const targetRecord = initial.data.records.find(record=>['白鹭','金腰燕','珠颈斑鸠'].every(name=>record.species_names.includes(name)));
      check(targetRecord, 'User screenshot record not found in the copied database');
      await click(`#records-body tr[data-id="${targetRecord.id}"] [data-action="edit"]`);
      await waitFor('document.querySelector("#record-dialog").open && document.querySelectorAll("#species-list .species-card").length>0', 'Open original record with cached blank IUCN fields');
      check(await evaluate("['白鹭','金腰燕','珠颈斑鸠'].every(name=>[...document.querySelectorAll('#species-list .species-card')].some(card=>card.querySelector('.species-name-text').textContent===name&&card.textContent.includes('IUCN LC')))"), 'Original editor still hides IUCN for egret, swallow or dove');
      await evaluate("[...document.querySelectorAll('#species-list .species-card')].find(card=>card.querySelector('.species-name-text').textContent==='白鹭').scrollIntoView({block:'center'})");
      await screenshot('unified-iucn-editor-verified.png');
      report.steps.push({ label: 'Original editor shows LC for all three reported birds without saving', ok: true });
      await click('#cancel-record');
      await waitFor('!document.querySelector("#record-dialog").open', 'Close original editor without changing user records');
    }
    report.steps.push({ label: 'Three requested overview cards match database summary', ok: true });
    await waitFor('document.querySelector(".brand-mark img")?.complete && document.querySelector(".brand-mark img").naturalWidth > 0', 'Shared Fairy Pitta logo loaded');
    check(await evaluate('document.querySelector("link[rel=icon]").href === document.querySelector(".brand-mark img").src && getComputedStyle(document.querySelector(".brand-mark img")).imageRendering === "pixelated"'), 'Logo and favicon differ or pixel rendering is disabled');
    report.steps.push({ label: 'Logo and favicon use the same pixel-art master', ok: true });
    for (const selector of ['#records-body', '#records-table thead', '.page-header', '.sidebar']) {
      await evaluate('window.scrollTo(0, 0)'); await delay(150);
      const point = await evaluate(`(()=>{const r=document.querySelector(${JSON.stringify(selector)}).getBoundingClientRect();return {x:Math.max(5,Math.min(innerWidth-5,r.left+r.width/2)),y:Math.max(5,Math.min(innerHeight-80,r.top+Math.min(30,r.height/2)))};})()`);
      await cdp('Input.dispatchMouseEvent', { type: 'mouseWheel', ...point, deltaX: 0, deltaY: 420 });
      await waitFor('window.scrollY > 100 && document.querySelector("#records-table-wrap").scrollTop === 0', `Global vertical wheel over ${selector}`);
    }
    await evaluate('window.scrollTo(0, 0)'); await delay(150);
    await screenshot('web-records-verified.png');
    await click(`#records-body tr[data-id="${id}"] [data-action="view"]`);
    await waitFor('document.querySelector("#record-dialog").open && document.querySelector("#location-input").value.length > 0', 'View an existing record');
    await click('#dialog-close');
    await waitFor('!document.querySelector("#record-dialog").open', 'Close record details');
    await click('#new-record');
    await waitFor('document.querySelector("#record-dialog").open', 'New record form');
    check(await evaluate('(()=>{const t=document.querySelector("#notes-input"),i=document.querySelector(".textarea-icon > svg");return t.getBoundingClientRect().left+parseFloat(getComputedStyle(t).paddingLeft)>=i.getBoundingClientRect().right+8;})()'), 'Notes text and icon overlap');
    report.steps.push({ label: 'Notes text begins beyond the icon with at least 8px gap', ok: true });
    await fill('#location-input', '桌面包验证地点'); await fill('#date-input', '2026-10-02');
    await fill('#notes-input', '档案验证笔记\n第二行：<img src=x onerror="window.__profileXss=true">');
    if (verifyMerged) {
      await fill('#species-input', '黑喉石䳭');
      await waitFor('[...document.querySelectorAll("#species-candidates button")].some(button=>button.dataset.name==="黑喉石䳭"&&button.textContent.includes("中国鸟类名录"))', 'Merged legacy stonechat appears with Chinese-list source');
      await screenshot('merged-stonechat-search-verified.png');
      await click('#species-candidates button[data-name="黑喉石䳭"]');
      await waitFor('document.querySelector("#species-list").textContent.includes("黑喉石䳭")', 'Legacy stonechat can be selected from merged candidates');
      await click('#species-list button[data-remove="0"]');
      await waitFor('document.querySelectorAll("#species-list .species-card").length===0', 'Remove preview species without writing to the database');
    }
    if (verifyAviList) {
      await fill('#species-input', 'Somali Ostrich');
      await waitFor('[...document.querySelectorAll("#species-candidates button")].some(button=>button.dataset.name==="灰颈鸵鸟"&&button.textContent.includes("AviList"))', 'English search displays AviList candidate and source');
      await screenshot('avilist-search-verified.png');
      await click('#species-candidates button[data-name="灰颈鸵鸟"]');
      await waitFor('document.querySelectorAll("#species-list .species-card").length === 1', 'New global AviList species added from candidate');
    }
    await fill('#species-input', verifyAviList ? 'Egretta garzetta' : '白鹭'); await click('#species-add');
    await waitFor(`document.querySelectorAll('#species-list .species-card').length === ${verifyAviList ? 2 : 1}`, 'Bird lookup and adding species');
    await screenshot('web-editor-verified.png');
    await click('#save-record');
    await waitFor(`!document.querySelector("#record-dialog").open && document.querySelectorAll("#records-body tr").length === ${count + 1}`, 'Save a new record and refresh list');
    const afterCreate = await evaluate('window.pywebview.api.list_records()');
    const created = afterCreate.data.records.find((r) => r.location === '桌面包验证地点');
    check(created, 'Created record missing');
    await click(`#records-body tr[data-id="${created.id}"] [data-action="edit"]`);
    await waitFor('document.querySelector("#record-dialog").open && document.querySelector("#location-input").value === "桌面包验证地点"', 'Open saved record for editing');
    check(await evaluate('!document.querySelector("#save-record").disabled && !document.querySelector("#species-add").disabled && !document.querySelector("#photo-import").disabled'), 'Editor controls stayed disabled after saving');
    await fill('#location-input', '桌面包验证地点已修改'); await click('#save-record');
    await waitFor('!document.querySelector("#record-dialog").open && document.querySelector("#records-body").textContent.includes("桌面包验证地点已修改")', 'Update an existing record');
    check((await evaluate('window.pywebview.api.list_records()')).data.total_records === count + 1, 'Editing created a duplicate');
    await click('#nav-stats');
    await waitFor(`!document.querySelector("#stats-page").hidden && document.querySelector("#stat-records").textContent === "${count + 1}"`, 'Statistics page loads');
    if (verifyAviList) {
      const data = await evaluate('window.pywebview.api.statistics("day")');
      check(data.ok && data.data.catalogue.avilist_species_count === 11172 && data.data.catalogue.species_count >= 11172 && data.data.catalogue.source.includes('AviList'), 'Packaged CSV missing, incomplete or silently fell back');
      report.catalogue = data.data.catalogue;
      if (verifyMerged) {
        check(data.data.catalogue.legacy_added_names > 0 && data.data.catalogue.species_count === data.data.catalogue.avilist_species_count + data.data.catalogue.legacy_added_names, 'Legacy candidate names were not merged');
        const namesByLevel = level => [...new Set(data.data.species_stats.filter(row=>row.badges.some(b=>b.kind==='protection'&&b.text===level)).map(row=>row.species_name))];
        const first = namesByLevel('一级'), second = namesByLevel('二级');
        check(first.includes('黄胸鹀') && first.includes('勺嘴鹬') && first.length === 2 && data.data.totals.level1 === 2, 'Two first-level species were not counted');
        check(second.length === data.data.totals.level2, 'Second-level card and species labels disagree');
        check(await evaluate(`document.querySelector('#stat-level1').textContent==='2' && document.querySelector('#stat-level2').textContent==='${second.length}'`), 'Rendered protection cards disagree with the resolved metadata');
        report.protectionCounts = { level1: 2, level2: second.length, firstLevelSpecies: first };
        report.steps.push({ label: 'Protection cards match merged metadata: bunting and sandpiper both counted', ok: true });
        await screenshot('merged-protection-cards-verified.png');
      }
      await evaluate('document.querySelector("button[data-species-name=灰颈鸵鸟]").click()');
      await waitFor('document.querySelector("#profile-title").textContent === "灰颈鸵鸟" && !document.querySelector("#profile-body").classList.contains("is-hidden")', 'Saved global species opens its dossier');
      check(await evaluate('document.querySelector("#profile-source").textContent.includes("AviList") && document.querySelector("#profile-risk").textContent.includes("VU")'), 'AviList source or global IUCN failed in dossier');
      await screenshot('avilist-profile-verified.png');
      await click('#profile-done');
      await evaluate('window.scrollTo(0,0)');
    }
    for (const granularity of ['month', 'quarter', 'year', 'day']) {
      await evaluate(`(()=>{const s=document.querySelector('#granularity');s.value=${JSON.stringify(granularity)};s.dispatchEvent(new Event('change',{bubbles:true}));})()`);
      await delay(500);
      check(await evaluate('document.querySelector("#stats-error").classList.contains("is-hidden")'), `Statistics failed: ${granularity}`);
      check(await evaluate('getComputedStyle(document.querySelector(".chart-axis-label")).stroke === "none"'), 'Chart text inherited icon stroke');
      check(await evaluate('(()=>{const boxes=[...document.querySelectorAll(".chart-x-label")].map(n=>n.getBoundingClientRect()).sort((a,b)=>a.left-b.left);return boxes.every((box,i)=>i===0 || box.left>boxes[i-1].right);})()'), `Chart dates overlap: ${granularity}`);
      report.steps.push({ label: `Chart ${granularity}: readable labels, no overlap`, ok: true });
    }
    await screenshot('web-statistics-verified.png');
    const chartData = await evaluate('window.pywebview.api.statistics("day")');
    const expectedBadges = chartData.data.species_stats.map(item => ({ name: item.species_name, labels: (item.badges || []).map(b => b.text) })).sort((a,b) => a.name.localeCompare(b.name));
    const actualBadges = await evaluate('[...document.querySelectorAll("#stats-body button[data-species-name]")].map(button=>({name:button.dataset.speciesName,labels:[...button.querySelectorAll(".species-status-tag")].map(b=>b.textContent)})).sort((a,b)=>a.name.localeCompare(b.name))');
    check(JSON.stringify(expectedBadges) === JSON.stringify(actualBadges), 'Statistics badges differ from species metadata');
    check(expectedBadges.some(item => item.labels.length > 0), 'No badge-bearing species in current verification data');
    check(await evaluate('[...document.querySelectorAll(".species-status-tag")].every(tag=>{const a=getComputedStyle(tag),b=getComputedStyle(tag.closest("button").querySelector(".species-name-label"));return tag.textContent!=="LC"&&a.fontSize===b.fontSize&&a.color===b.color&&parseFloat(a.borderRadius)>0&&tag.title.length>0;})'), 'Badges must hide LC and use rounded rectangles with matching name font size and color');
    report.badges = { speciesWithBadges: actualBadges.filter(item=>item.labels.length).length, labels: [...new Set(actualBadges.flatMap(item=>item.labels))] };
    report.steps.push({ label: 'National protection and non-LC badges match metadata; size/color match bird names', ok: true });
    await evaluate('document.querySelector(".species-status-tag").scrollIntoView({block:"center"})');
    await screenshot('web-species-badges-verified.png');
    await click('.species-status-tag');
    await waitFor('document.querySelector("#profile-dialog").open && !document.querySelector("#profile-body").classList.contains("is-hidden")', 'Clicking a status badge opens its bird dossier');
    await click('#profile-done');
    await evaluate('window.scrollTo(0,0)');
    const points = chartData.data.timeline.points;
    const bars = await evaluate('[...document.querySelectorAll(".chart-bar")].map(n=>Number(n.dataset.newSpecies))');
    check(JSON.stringify(bars) === JSON.stringify(points.map(p => p.new_species)), 'Bars do not show newly discovered species');
    check(await evaluate('document.querySelectorAll(".chart-line-total").length === 1 && document.querySelectorAll(".chart-line-period").length === 0'), 'Chart must contain one cumulative curve');
    const hoverIndex = Math.floor(points.length / 2);
    const hoverPoint = points[hoverIndex];
    const hoverPosition = await evaluate(`(()=>{const r=document.querySelectorAll('.chart-point-total')[${hoverIndex}].getBoundingClientRect();return {x:r.left+r.width/2,y:r.top+r.height/2-16};})()`);
    report.hoverTarget = await evaluate(`document.elementFromPoint(${hoverPosition.x},${hoverPosition.y})?.className?.baseVal || document.elementFromPoint(${hoverPosition.x},${hoverPosition.y})?.className`);
    await evaluate('window.__hoverDiagnostics={redraws:0,events:[]}; new MutationObserver(()=>window.__hoverDiagnostics.redraws++).observe(document.querySelector("#timeline-chart"),{childList:true});document.addEventListener("pointermove",e=>{if(window.__hoverDiagnostics.events.length<8)window.__hoverDiagnostics.events.push({x:e.clientX,y:e.clientY,target:e.target.tagName})},{capture:true});');
    await cdp('Input.dispatchMouseEvent', { type: 'mouseMoved', ...hoverPosition });
    await delay(250);
    report.hoverDiagnostics = await evaluate('(()=>{const c=document.querySelector("#timeline-chart"),s=document.querySelector(".chart-svg"),style=getComputedStyle(c);return {...window.__hoverDiagnostics,pointerExpected:'+JSON.stringify(hoverPosition)+',clientWidth:c.clientWidth,contentWidth:c.getBoundingClientRect().width-parseFloat(style.paddingLeft)-parseFloat(style.paddingRight),viewBox:s.getAttribute("viewBox"),tooltipVisible:!document.querySelector(".chart-hovercard").classList.contains("is-hidden")};})()');
    check(report.hoverDiagnostics.redraws === 0, 'ResizeObserver repeatedly redraws the chart during hover');
    await waitFor('!document.querySelector(".chart-hovercard").classList.contains("is-hidden")', 'Real pointer hover above a curve point shows detail');
    const tooltip = await evaluate('document.querySelector(".chart-hovercard").textContent');
    check(tooltip.includes(`日期：${hoverPoint.label}`), 'Hover date mismatch');
    check(tooltip.includes(`${hoverPoint.records > 1 ? '当天' : '当次'}加新：${hoverPoint.new_species} 种`), 'Hover newly discovered species mismatch');
    check(tooltip.includes(`累计鸟种：${hoverPoint.cumulative} 种`), 'Hover cumulative species mismatch');
    check(await evaluate('(()=>{const c=document.querySelector("#timeline-chart").getBoundingClientRect(),t=document.querySelector(".chart-hovercard").getBoundingClientRect();return t.left>=c.left&&t.right<=c.right&&t.top>=c.top&&t.bottom<=c.bottom;})()'), 'Tooltip clipped by chart boundary');
    report.steps.push({ label: 'Pale new-species bars, cumulative curve and all three hover detail values verified', ok: true });
    await screenshot('web-statistics-hover-verified.png');
    await evaluate('window.scrollTo(0,document.body.scrollHeight);document.querySelector("button[data-species-name=白鹭]").click()');
    await waitFor('document.querySelector("#profile-dialog").open && !document.querySelector("#profile-body").classList.contains("is-hidden")', 'Species name opens a complete bird dossier');
    const profile = await evaluate('window.pywebview.api.get_species_profile("白鹭")');
    check(profile.ok && profile.data.summary.record_count === initialProfile.data.summary.record_count + 1, 'Dossier visit count does not reflect created record');
    report.profile = profile.data.summary;
    if (verifyAviList) check(profile.data.conservation.label === '无危（LC）' && profile.data.metadata_source.includes('中国鸟类名录'), 'Dossier failed to use the matching old catalogue LC');
    check(await evaluate(`document.querySelector('#profile-count').textContent === '${profile.data.summary.record_count}' && document.querySelector('#profile-place-count').textContent === '${profile.data.summary.location_count}' && document.querySelector('#profile-first').textContent === ${JSON.stringify(profile.data.summary.first_date)} && document.querySelector('#profile-last').textContent === ${JSON.stringify(profile.data.summary.last_date)}`), 'Dossier summary does not match dates and counts');
    check(await evaluate('document.querySelector("#profile-title").textContent === "白鹭" && document.querySelectorAll("#profile-history > li").length === Number(document.querySelector("#profile-count").textContent)'), 'Dossier title or history length mismatch');
    check(await evaluate('document.querySelector("#profile-history").textContent.includes("桌面包验证地点已修改") && document.querySelector("#profile-history").textContent.includes("<img src=x") && !document.querySelector("#profile-history img") && !window.__profileXss'), 'Updated record, multiline note or safe text rendering failed');
    check(await evaluate('document.querySelector("#profile-protection-copy").textContent.length > 0 && document.querySelector("#profile-risk-copy").textContent.length > 0 && document.querySelector("#profile-source").textContent.includes("不自动更新")'), 'Chinese conservation explanations or data source missing');
    report.steps.push({ label: 'Bird dossier dates, visit/place counts, history and Chinese conservation explanations verified', ok: true });
    await screenshot('web-species-profile-verified.png');
    await click(`#profile-history button[data-record-id="${created.id}"]`);
    await waitFor('document.querySelector("#record-dialog").open && document.querySelector("#location-input").value === "桌面包验证地点已修改"', 'Dossier history opens its original record');
    await click('#dialog-close');
    await waitFor('!document.querySelector("#record-dialog").open && document.querySelector("#profile-dialog").open && document.activeElement.matches("#profile-history button")', 'Record details close back to dossier with focus restored');
    await cdp('Emulation.setDeviceMetricsOverride', { width: 640, height: 720, deviceScaleFactor: 1, mobile: false });
    await delay(300);
    check(await evaluate('(()=>{const d=document.querySelector("#profile-dialog"),c=document.querySelector("#profile-content"),r=d.getBoundingClientRect();return r.left>=0&&r.right<=innerWidth&&r.top>=0&&r.bottom<=innerHeight&&c.scrollWidth<=c.clientWidth+1&&c.scrollHeight>c.clientHeight;})()'), 'Dossier overflows a small viewport or cannot scroll');
    await screenshot('web-species-profile-small-verified.png');
    await cdp('Emulation.clearDeviceMetricsOverride');
    await delay(350);
    await click('#profile-done');
    await waitFor('!document.querySelector("#profile-dialog").open', 'Close bird dossier');
    await cdp('Page.bringToFront');
    await evaluate('document.querySelector("button[data-species-name=白鹭]").focus()');
    await cdp('Input.dispatchKeyEvent', { type: 'keyDown', key: 'Enter', code: 'Enter', windowsVirtualKeyCode: 13, nativeVirtualKeyCode: 13, text: '\r', unmodifiedText: '\r' });
    await cdp('Input.dispatchKeyEvent', { type: 'keyUp', key: 'Enter', code: 'Enter', windowsVirtualKeyCode: 13, nativeVirtualKeyCode: 13 });
    await waitFor('document.querySelector("#profile-dialog").open && !document.querySelector("#profile-body").classList.contains("is-hidden")', 'Keyboard opens bird dossier');
    await cdp('Input.dispatchKeyEvent', { type: 'rawKeyDown', key: 'Escape', code: 'Escape', windowsVirtualKeyCode: 27, nativeVirtualKeyCode: 27 });
    await cdp('Input.dispatchKeyEvent', { type: 'keyUp', key: 'Escape', code: 'Escape', windowsVirtualKeyCode: 27, nativeVirtualKeyCode: 27 });
    await waitFor('!document.querySelector("#profile-dialog").open && document.activeElement.matches("button[data-species-name=白鹭]")', 'Escape closes dossier and restores species-button focus');
    // Simulate a failed read without writing to the copied database, then retry the real bridge.
    await evaluate('window.__realProfileApi=window.pywebview.api.get_species_profile;window.pywebview.api.get_species_profile=async()=>({ok:false,error:"验证读取失败"});document.querySelector("button[data-species-name=白鹭]").click()');
    await waitFor('!document.querySelector("#profile-error").classList.contains("is-hidden") && document.querySelector("#profile-body").classList.contains("is-hidden")', 'Dossier read failure hides stale content and offers retry');
    await evaluate('window.pywebview.api.get_species_profile=window.__realProfileApi');
    await click('#profile-retry');
    await waitFor('!document.querySelector("#profile-body").classList.contains("is-hidden") && document.querySelector("#profile-error").classList.contains("is-hidden")', 'Dossier retry recovers the real data');
    await click('#profile-done');
    await click('#nav-records');
    await click(`#records-body tr[data-id="${created.id}"] [data-action="delete"]`);
    await waitFor('document.querySelector("#confirm-dialog").open', 'Delete confirmation');
    await click('#confirm-accept');
    await waitFor(`document.querySelectorAll("#records-body tr").length === ${count}`, 'Delete record and refresh list');
    const final = await evaluate('window.pywebview.api.list_records()');
    check(final.data.total_records === count, 'Final database count changed');
    check(!(await evaluate(`window.pywebview.api.get_record(${created.id})`)).ok, 'Deleted record remains readable');
    await click('#nav-stats');
    await waitFor(`document.querySelector('#stat-records').textContent === '${count}'`, 'Statistics refresh after deleting verification record');
    await evaluate('document.querySelector("button[data-species-name=白鹭]").click()');
    await waitFor(`!document.querySelector('#profile-body').classList.contains('is-hidden') && document.querySelector('#profile-count').textContent === '${initialProfile.data.summary.record_count}'`, 'Reopened dossier reflects record deletion');
    check(await evaluate(`!document.querySelector('#profile-history button[data-record-id="${created.id}"]')`), 'Deleted visit remained in dossier');
    await click('#profile-done');
    if (verifyUnified) {
      const beforeTaxon = await evaluate('window.pywebview.api.statistics("day")');
      const beforePheasant = await evaluate('window.pywebview.api.get_species_profile("雉鸡")');
      const taxonIds = [];
      try {
        const names = await evaluate('window.pywebview.api.suggest_species("Phasianus colchicus")');
        check(names.ok && names.data.names.length === 1 && names.data.names[0] === '环颈雉', 'Same pheasant remained duplicated in search');
        for (const name of ['雉鸡','环颈雉']) {
          const result = await evaluate(`window.pywebview.api.save_record(${JSON.stringify({location:'统一鸟种验证',date:'2050-01-01',species:[{species_name:name}]})})`);
          check(result.ok, 'Canonical-species verification record failed to save');
          taxonIds.push(result.data.record_id);
        }
        const taxonStats = await evaluate('window.pywebview.api.statistics("day")');
        check(taxonStats.data.totals.species === beforeTaxon.data.totals.species + (beforePheasant.ok ? 0 : 1), 'Old and new pheasant names were counted as separate species');
        const oldProfile = await evaluate('window.pywebview.api.get_species_profile("雉鸡")');
        const newProfile = await evaluate('window.pywebview.api.get_species_profile("环颈雉")');
        check(oldProfile.ok && newProfile.ok && oldProfile.data.summary.record_count === newProfile.data.summary.record_count && oldProfile.data.summary.record_count === (beforePheasant.ok ? beforePheasant.data.summary.record_count : 0) + 2, 'Aliases did not share one dossier');
        const secondVisit = await evaluate(`window.pywebview.api.get_record(${taxonIds[1]})`);
        check(!secondVisit.data.species[0].is_lifer, 'Same species was marked new twice under its old/new names');
        report.steps.push({ label: 'Old/new pheasant aliases share one total, one dossier and one lifer history', ok: true });
      } finally {
        for (const id of taxonIds) await evaluate(`window.pywebview.api.delete_record(${id})`);
      }
      check((await evaluate('window.pywebview.api.list_records()')).data.total_records === count, 'Temporary alias records were not removed');
    }
    report.resources = await evaluate('performance.getEntriesByType("resource").map(r=>r.name.split("/").pop())');
    check(['app.js', 'editor.js', 'chart.js', 'profile.js'].every((name) => report.resources.includes(name)), 'Frontend module missing');
    check(report.consoleErrors.length === 0, 'Browser console errors recorded');
    report.ok = true;
  }
} catch (error) {
  report.ok = false; report.error = String(error.stack || error);
  if (ws?.readyState === WebSocket.OPEN) { try { await screenshot('web-verification-failed.png'); } catch { /* Preserve original failure. */ } }
  process.exitCode = 1;
} finally {
  ws?.close();
  // Kill only this diagnostic executable and its child processes.
  if (child.pid && child.exitCode === null) spawnSync('taskkill', ['/PID', String(child.pid), '/T', '/F'], { windowsHide: true, stdio: 'ignore' });
  report.originalFiles = [];
  for (const file of originalFiles) {
    const after = await hashOrMissing(path.join(root, file));
    report.originalFiles.push({ path: file, sha256: after, unchanged: before[file] === after });
    if (before[file] !== after) { report.ok = false; process.exitCode = 1; }
  }
  try { report.applicationLog = await readFile(path.join(temporary, 'localappdata/BirdRecorder/logs/desktop.log'), 'utf8'); } catch { /* Log may be unavailable if host did not start. */ }
  report.finished = new Date().toISOString();
  await writeFile(output, JSON.stringify(report, null, 2), 'utf8');
  console.log(JSON.stringify({ ok: report.ok, output, recordCount: report.recordCount, error: report.error, steps: report.steps.length }));
}
