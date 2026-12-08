/* Orang dan wajah PC, dipakai peta Dashboard dan halaman lain. Satu PC selalu berwajah sama. */
'use strict';
/* angka tetap dari MAC, supaya satu PC selalu punya wajah yang sama */
const face=m=>{let h=7;for(const c of m)h=(h*31+c.charCodeAt(0))%99991;return h};

/* ---------- warna ---------- */
const STOP=[0,12,24,72,168];
const pos=u=>{if(u>=168)return 4;let i=0;while(u>=STOP[i+1])i++;return i+(u-STOP[i])/(STOP[i+1]-STOP[i])};
const hx=h=>[1,3,5].map(i=>parseInt(h.slice(i,i+2),16)),css=c=>`rgb(${c.map(Math.round).join()})`;
const mix=(a,b,t)=>a.map((v,i)=>v+(b[i]-v)*t),blend=(a,b,t)=>css(mix(hx(a),hx(b),t));
const dk=(h,t)=>blend(h,'#1a1026',t),lt=(h,t)=>blend(h,'#ffffff',t);
/* PC pelayanan boleh menyala terus, jadi tidak pernah capek */
const tired=(p,u)=>p.role=='pelayanan'||u==null?0:pos(Math.max(0,u));
const RED=[0,.05,.5,.8,1],redOf=v=>{const i=Math.min(3,Math.floor(v));return RED[i]+(RED[i+1]-RED[i])*(v-i)};

/* ---------- aset pixel, semuanya digambar kode ---------- */
const cnv=(w,h)=>{const c=document.createElement('canvas');c.width=w;c.height=h;return c};
function spr(w,h,fn,line='#2a1a2b'){const c=cnv(w,h),x=c.getContext('2d',{willReadFrequently:true});fn((col,a,b,cw=1,ch=1)=>{x.fillStyle=col;x.fillRect(a,b,cw,ch)},x);
  if(line){const s=x.getImageData(0,0,w,h).data,on=(i,j)=>i>=0&&j>=0&&i<w&&j<h&&s[(j*w+i)*4+3]>200;x.fillStyle=line;for(let j=0;j<h;j++)for(let i=0;i<w;i++)if(!on(i,j)&&(on(i-1,j)||on(i+1,j)||on(i,j-1)||on(i,j+1)))x.fillRect(i,j,1,1)}
  return c}
const SK=['#f6cfa6','#eab98a','#d69a68','#b97a4c'],HR=['#2b1d24','#3d2620','#593725','#1f2230','#6b4a3a'],HJ=['#f0e6d6','#7fb3c8','#c98a9b','#5c6fa3','#8aa77a','#4f9a94','#6e5a86'];
const UNI={LOKET:['#3f7fc1','#24374f'],KASIR:['#c99533','#3a3040'],REKMED:['#8a6bb5','#322c48'],IGD:['#4f74c9','#26335a'],POLI:['#f2f2ee','#3c4a66'],FARMASI:['#79b65a','#37473a'],ADM:['#d8dde8','#2f3a52'],RANAP:['#e58fa6','#7a4257'],LAB:['#f4f4f0','#4c5f7c'],RAD:['#6a89c9','#2c3b5e'],IT:['#39465e','#222a3b']};
const look=p=>{if(p.look)return p.look;const r=n=>((p.i*7919+n*104729+p.i*p.i*31)%9973)/9973,u=p.name.split('-')[0],v=p.role=='pelayanan',c=v?['#14b8a6','#1d3f4a']:UNI[u]||[['#b0703f','#3a2c2c'],['#5a6b9c','#2a3048'],['#9c5a78','#3a2838']][p.i%3];return p.look={vest:v,id:p.i+u+(v?'v':''),sk:SK[Math.floor(r(1)*4)],hr:HR[Math.floor(r(2)*5)],st:Math.floor(r(3)*8),hj:HJ[Math.floor(r(4)*7)],gl:r(5)<.2,top:c[0],leg:c[1],coat:!v&&['POLI','LAB'].includes(u)}};
const cache=new Map(),memo=(k,f)=>{let v=cache.get(k);if(!v)cache.set(k,v=f());return v};
/* kepala 14x14 pada ox,oy; st 0-2 hijab, 3-4 rambut panjang, 5-7 pendek */
function head(b,l,ox,oy,view,red,ex,shut){
  const R=(c,x,y,w,h)=>b(c,ox+x,oy+y,w,h),sk=red>0?css(mix(mix(hx(l.sk),[226,52,44],Math.min(1,red*.98)),[198,18,30],Math.max(0,(red-.72)*3.5))):l.sk,sd=sk.startsWith('#')?dk(sk,.16):css(mix(sk.match(/\d+/g).map(Number),[60,8,30],.2)),
  hj=l.st<3,H=hj?l.hj:l.hr,h2=dk(H,.22),h3=lt(H,hj?.25:.16);
  if(view=='b'){R(H,1,1,12,12);R(H,0,3,14,8);R(h3,3,1,6,1);R(h2,1,10,12,3);if(hj)R(H,1,12,12,4);else if(l.st<5)R(h2,2,13,10,3);return}
  const s=view=='s';
  R(H,1,1,12,11);R(H,0,3,14,7);
  if(s){R(sk,6,4,7,9);R(sk,5,5,9,6);R(sd,6,12,6,1)}else{R(sk,2,4,10,9);R(sk,1,5,12,6);R(sd,3,12,8,1)}
  if(hj){R(H,0,2,14,3);R(h3,3,1,7,1);if(s){R(H,0,4,6,11);R(H,5,12,6,3);R(h2,1,12,4,3)}else{R(H,0,4,2,10);R(H,12,4,2,10);R(H,2,13,10,3);R(h2,3,14,8,1);R(h2,1,11,1,3);R(h2,12,11,1,3)}}
  else{R(H,1,1,12,3);R(h3,3,1,6,1);R(H,0,3,14,2);
    if(s){R(H,0,3,6,l.st<5?12:7);R(H,10,4,4,1)}
    else{if(l.st==3){R(H,0,4,2,12);R(H,12,4,2,12);R(H,2,5,4,1)}else if(l.st==4){R(H,0,4,2,8);R(H,12,4,2,8);R(H,4,-1,6,3);R(h3,5,-1,3,1);R(H,8,5,4,1)}
      else if(l.st==5){R(H,2,5,6,1);R(H,0,4,1,3);R(H,13,4,1,3)}else if(l.st==6){R(H,3,0,3,1);R(H,8,0,3,1);R(H,9,5,3,1)}else{R(H,2,5,2,1);R(H,6,5,2,1);R(H,10,5,2,1)}}}
  const E='#241726',y=7;
  if(s){if(shut||ex>=3)R(E,9,y+1,3,1);else R(E,10,y,2,ex==2?2:3);if(ex>1)R(sd,10,y+3,2,1);R(ex>2?'#5a0f1c':'#8d3a3a',11,11,2,1);return}
  if(ex==4){R(E,2,y+2,1,1);R(E,3,y+1,3,1);R(E,8,y+1,3,1);R(E,11,y+2,1,1);R(sd,3,y+3,3,1);R(sd,8,y+3,3,1)}else if(shut){R(E,3,y+1,3,1);R(E,8,y+1,3,1)}
  else for(const x of [3,9]){if(ex<2){R(E,x,y,2,3);R('#fff',x,y,1,1)}else{R('#fff',x,y+1,2,2);R(E,x+(x==3?1:0),y+1,1,2);R(E,x,y,2,1);R(E,x==3?2:11,y+1,1,1);if(ex>1)R(css(mix([90,20,50],[60,10,30],red)),x,y+3,2,1)}}
  if(l.gl){const g='#2f3a4d';R(g,2,y-1,4,1);R(g,8,y-1,4,1);R(g,6,y,2,1);R(g,2,y,1,3);R(g,11,y,1,3)}
  const m='#7c2a30';if(shut&&ex<2)R(m,6,11,2,1);else if(ex==0){R(m,5,10,1,1);R(m,8,10,1,1);R(m,6,11,2,1)}else if(ex==1)R(m,5,11,4,1);else if(ex==2){R(m,6,10,3,1);R(m,5,11,1,1);R(m,9,11,1,1)}else{R('#4a0a18',5,10,4,ex==4?3:2);R('#ff9aa0',6,ex==4?12:11,2,1)}
  if(ex<2&&!shut){R(css(mix(hx(l.sk),[235,100,90],.4)),2,10,2,1);R(css(mix(hx(l.sk),[235,100,90],.4)),10,10,2,1)}
}
/* badan 24x32, kaki di baris 30 */
function person(l,view,fr,red,ex,shut){return memo([l.id,view,fr,red,ex,shut].join(),()=>spr(24,32,b=>{
  const t=l.top,t2=dk(t,.2),sk=l.sk,g=l.leg,up=fr%2,sit=view=='d';
  if(view=='s'){const a=[[0,0],[3,-3],[0,0],[-3,3]][fr];b(dk(g,.25),10+a[1],24,4,4);b('#2c2433',10+a[1],28,5,2);b(g,10+a[0],24,4,4);b('#3b3042',10+a[0],28,5,2);b(t,8,16-up,8,9);b(t2,8,22-up,8,3);b(t2,10+(a[0]>>1),17-up,3,6);b(sk,10+(a[0]>>1),23-up,3,2)}
  else{const a=fr==1?[0,2]:fr==3?[2,0]:[0,0];
    if(!sit){b(g,8,24,3,5-a[0]);b(g,13,24,3,5-a[1]);b('#2c2433',8,28-a[0],3,2);b('#2c2433',13,28-a[1],3,2)}
    if(sit)b(t,7,16,10,4);else{b(t,7,16-up,10,9);b(t2,7,23-up,10,2)}
    if(sit){const k=fr%2;b(t2,5,18,3,4);b(t2,16,18,3,4);b(sk,7,20+k,3,2);b(sk,14,21-k,3,2)}else{b(t2,5,17-up,2,6);b(t2,17,17-up,2,6);b(sk,5,23-up,2,2);b(sk,17,23-up,2,2)}
    if(view!='b'){const y=sit?16:16-up;if(l.coat){const h=sit?4:8;b('#4f8fa8',11,y,2,h-1);b('#d5d8dc',10,y,1,h);b('#d5d8dc',13,y,1,h)}else{b(lt(t,.4),11,y,2,3);if(!sit)b('#fff',14,19-up,2,2)}}}
  head(b,l,5,3-(sit?0:up),sit?'f':view,red,ex,shut)}))}
/* potret untuk panel */
const faceUrl=(l,v,sleep)=>memo('u'+[l.id,Math.round(redOf(v)*12),Math.floor(v),sleep].join(),()=>{const c=cnv(18,18),x=c.getContext('2d');x.drawImage(person(l,'d',0,Math.round(redOf(v)*12)/12,Math.floor(v),!!sleep),-3,-1);if(v>=2&&!sleep){x.fillStyle='#bfeaff';x.fillRect(15,5,1,2);x.fillRect(14,7,2,2)}return c.toDataURL()});

/* wajah di halaman biasa: <img data-mac data-name data-role data-up>, data-up = jam menyala, kosong bila mati */
for(const i of document.querySelectorAll('img[data-mac]')){const d=i.dataset,p={i:face(d.mac),name:d.name,role:d.role},u=d.up===''?null:+d.up;i.src=faceUrl(look(p),tired(p,u),u==null)}
for(const i of document.querySelectorAll('img[data-logo]'))i.src=faceUrl({id:'G',sk:SK[0],hr:HR[1],st:0,hj:'#ffcb52',gl:false,top:'#3f7fc1',leg:'#24374f'},0);
