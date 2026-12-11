// Rekam jejak Chrome headless saat dashboard diperkecil, ringkas per thread dan nama kejadian. node jejak.mjs <url> [setup-js]
import { spawn } from 'node:child_process';
const [url, setup = '__U.zoomTo(__U.levels()[0])'] = process.argv.slice(2);
const port = 9333 + Math.floor(Math.random() * 500);
const ch = spawn('C:/Program Files/Google/Chrome/Application/chrome.exe', ['--headless=new', `--remote-debugging-port=${port}`, `--user-data-dir=${process.env.TEMP}\\ukur-chrome-${port}`, '--window-size=1600,860', '--no-first-run', 'about:blank'], { stdio: 'ignore' });
const sleep = ms => new Promise(r => setTimeout(r, ms));
let ws;
for (let i = 0; i < 40; i++) { await sleep(250); try { const l = await (await fetch(`http://127.0.0.1:${port}/json/version`)).json(); ws = new WebSocket(l.webSocketDebuggerUrl); break } catch {} }
await new Promise(r => ws.onopen = r);
let id = 0; const wait = {}, ev = [];let done;
ws.onmessage = e => { const m = JSON.parse(e.data); if (m.id && wait[m.id]) { wait[m.id](m); delete wait[m.id] } else if (m.method == 'Tracing.dataCollected') ev.push(...m.params.value); else if (m.method == 'Tracing.tracingComplete') done(); };
const send = (method, params = {}, sessionId) => new Promise(r => { const i = ++id; wait[i] = r; ws.send(JSON.stringify({ id: i, method, params, sessionId })) });
const { result: { targetId } } = await send('Target.createTarget', { url: 'about:blank' });
const { result: { sessionId } } = await send('Target.attachToTarget', { targetId, flatten: true });
const evl = async x => (await send('Runtime.evaluate', { expression: x, awaitPromise: true, returnByValue: true }, sessionId)).result;
await send('Page.navigate', { url }, sessionId);
await sleep(12000);
console.log(JSON.stringify((await evl(setup)).result));
await sleep(3000);
await send('Tracing.start', { traceConfig: { includedCategories: ['devtools.timeline', 'toplevel', 'gpu', 'cc', 'viz', 'skia', 'blink', 'disabled-by-default-devtools.timeline', 'v8.execute'] }, transferMode: 'ReportEvents' });
await sleep(5000);
const fin = new Promise(r => done = r); await send('Tracing.end'); await fin;
const th = {}; for (const e of ev) if (e.ph == 'M' && e.name == 'thread_name') th[e.pid + ':' + e.tid] = e.args.name;
const agg = {};
for (const e of ev) if (e.ph == 'X' && e.dur) { const t = th[e.pid + ':' + e.tid] || '?'; const k = t + ' | ' + e.name; (agg[k] ??= [0, 0]); agg[k][0] += e.dur / 1000; agg[k][1]++ }
const top = Object.entries(agg).sort((a, b) => b[1][0] - a[1][0]).slice(0, 30);
for (const [k, [ms, n]] of top) console.log(ms.toFixed(0).padStart(7), 'ms', String(n).padStart(6), 'x ', k);
ws.close(); ch.kill();
