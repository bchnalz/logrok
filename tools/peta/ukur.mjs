// Ukur dashboard LOG-ROK di Chrome headless lewat CDP. node ukur.mjs <url> <label>
import { spawn } from 'node:child_process';
const [url, label] = process.argv.slice(2);
const port = 9333 + Math.floor(Math.random() * 500);
const dir = process.env.TEMP + '\\ukur-chrome-' + port;
const ch = spawn('C:/Program Files/Google/Chrome/Application/chrome.exe', ['--headless=new', `--remote-debugging-port=${port}`, `--user-data-dir=${dir}`, '--window-size=1600,860', '--no-first-run', '--disable-background-timer-throttling', '--disable-renderer-backgrounding', 'about:blank'], { stdio: 'ignore' });
const sleep = ms => new Promise(r => setTimeout(r, ms));
let ws;
for (let i = 0; i < 40; i++) { await sleep(250); try { const l = await (await fetch(`http://127.0.0.1:${port}/json`)).json(); const p = l.find(t => t.type == 'page'); if (p) { ws = new WebSocket(p.webSocketDebuggerUrl); break } } catch {} }
await new Promise(r => ws.onopen = r);
let id = 0; const wait = {};
ws.onmessage = e => { const m = JSON.parse(e.data); if (m.id && wait[m.id]) { wait[m.id](m); delete wait[m.id] } };
const send = (method, params = {}) => new Promise(r => { const i = ++id; wait[i] = r; ws.send(JSON.stringify({ id: i, method, params })) });
const ev = async x => { const r = await send('Runtime.evaluate', { expression: x, awaitPromise: true, returnByValue: true }); if (r.result.exceptionDetails) throw new Error(JSON.stringify(r.result.exceptionDetails)); return r.result.result.value };
await send('Page.navigate', { url });
await sleep(12000);
const info = await ev(`(()=>{const c=[...document.querySelectorAll('canvas')].sort((a,b)=>b.width*b.height-a.width*a.height)[0];return {pcs:__U.pcs().length,tiles:__U.tiles().length,cw:c.width,ch:c.height,z:+__U.cam.z.toFixed(3),levels:__U.levels().map(v=>+v.toFixed(3)),gl:(()=>{try{const g=document.createElement('canvas').getContext('webgl');return g.getParameter(g.getExtension('WEBGL_debug_renderer_info').UNMASKED_RENDERER_WEBGL)}catch(e){return 'none'}})()}})()`);
console.log(label, JSON.stringify(info));
const run = async (name, setup) => {
  await ev(setup); await sleep(2500);
  const r = await ev(`new Promise(res=>{__P.length=0;const t=[];let a=performance.now();const end=a+6000;const f=n=>{t.push(n-a);a=n;if(n<end)requestAnimationFrame(f);else{const P=__P,cols=['hidup','gerakPeta','latar','sprite','cahaya_atas','teks','total'],o={frames:P.length};cols.forEach((c,k)=>{const v=P.map(r=>r[k]).sort((x,y)=>x-y);o[c]=v.length?[+(v.reduce((x,y)=>x+y,0)/v.length).toFixed(2),+v[Math.floor(v.length*.95)].toFixed(2)]:null});t.sort((x,y)=>x-y);o.rafMs=[+(t.reduce((x,y)=>x+y,0)/t.length).toFixed(1),+t[Math.floor(t.length*.95)].toFixed(1)];res(o)}};requestAnimationFrame(f)})`);
  const v=await ev('(()=>{const U=__U,c=U.cam;return {z:+c.z.toFixed(2),L:typeof LEMBAR!="undefined"?LEMBAR.info():null}})()');console.log(' ', name, JSON.stringify(v), JSON.stringify(r));
};
if (process.argv[4] == 'sama') {
  await run('jauh', '__U.zoomTo(__U.levels()[0])');
  await run('jauh, 4 rupa saja', '(()=>{const P=__U.pcs(),L=P.slice(0,4).map(p=>p.look);if(L.some(x=>!x))return "nolook";P.forEach((p,i)=>p.look=L[i%4]);return 1})()');
} else {
await run('awal', '0');
await run('jauh', '__U.zoomTo(__U.levels()[0])');
await run('dekat z2', '__U.zoomTo(2)');
}
ws.close(); ch.kill();
