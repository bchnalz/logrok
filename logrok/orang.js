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
/* semua PC, termasuk pelayanan, makin lelah makin lama menyala (keputusan tim 11-12-2026) */
const tired=(p,u)=>u==null?0:pos(Math.max(0,u));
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
/* ---------- tokoh: gaya game "Sudah Dicoba Restart" ----------
   Tokoh 16x24 dari bagian-bagian kotak "x y w h", tiap bagian bisa diberi outline 1px, cahaya dari kiri atas.
   Kepala baris 3-12, badan 13-17, pinggul 18-19, kaki 20-21, sepatu 22-23. Di peta digambar 1,25x,
   jadi seukuran orang lama (24x32). Kanvas disimpan 2x supaya tetap tajam saat diperbesar. */
const TK=(()=>{
const INK='#2a2f38',MATA='#22262e',PIPI='#e79a8a',MULUT='#a25a4a',K=2,SC=1.25;
const hex=c=>'#'+c.map(v=>Math.max(0,Math.min(255,Math.round(v))).toString(16).padStart(2,'0')).join('');
const gelap=(h,f)=>hex(hx(h).map(v=>v*f)),terang=(h,f=.25)=>hex(hx(h).map(v=>v+(255-v)*f));
const kotak=s=>s?s.split(',').map(r=>r.trim().split(/\s+/).map(Number)):[];
const cermin=s=>kotak(s).map(([x,y,w,h])=>`${16-x-w} ${y} ${w} ${h}`).join(',');
function lukis(x,g,ox,oy){for(const b of g.B){const dx=(b.dx||0)+ox,dy=(b.dy||0)+oy;
  if(b.o){const isi=new Set;for(const [,s] of b.L)for(const [a,c,w,h] of kotak(s))for(let j=c;j<c+h;j++)for(let i=a;i<a+w;i++)isi.add((j+50)*1000+i+50);
    x.fillStyle=b.o;const ok=new Set;for(const k of isi){const j=Math.floor(k/1000)-50,i=k%1000-50;for(const [a,c] of [[i-1,j],[i+1,j],[i,j-1],[i,j+1]]){const kk=(c+50)*1000+a+50;if(!isi.has(kk)&&!ok.has(kk)){ok.add(kk);x.fillRect(a+dx,c+dy,1,1)}}}}
  for(const [c,s] of b.L){x.fillStyle=c;for(const [a,d,w,h] of kotak(s))x.fillRect(a+dx,d+dy,w,h)}}}
const RAMBUT={
  keriting:{d:'4 3 8 1,3 4 10 3,2 5 1 4,13 5 1 4,3 7 1 2,12 7 1 2,5 2 2 1,9 2 2 1',hi:'5 4 1 1,8 5 1 1,11 4 1 1,6 3 1 1',b:'4 3 8 1,3 4 10 8,2 5 12 5,5 2 2 1,9 2 2 1',s:'4 3 8 1,3 4 10 3,2 5 2 6,4 7 3 5,5 2 2 1,9 2 2 1',shi:'6 4 1 1,10 4 1 1,3 7 1 1'},
  sanggul:{d:'5 4 6 1,4 5 8 2,4 7 1 2,11 7 1 2,10 2 3 3',hi:'6 5 2 1,11 2 1 1',b:'5 4 6 1,4 5 8 6,6 9 4 3',s:'5 4 6 1,4 5 8 2,4 7 3 4,1 6 3 3',shi:'6 5 2 1,2 6 1 1'},
  pendek:{d:'5 4 6 1,4 5 8 2,4 7 1 1,11 7 1 1',hi:'6 5 2 1',b:'5 4 6 1,4 5 8 6',s:'5 4 6 1,4 5 8 2,4 7 3 3',shi:'6 5 2 1'},
  panjang:{d:'5 3 6 1,4 4 8 3,3 5 1 9,12 5 1 9,4 7 1 7,11 7 1 7',hi:'6 4 2 1,3 6 1 2',b:'5 3 6 1,4 4 8 3,3 5 10 10',s:'5 3 6 1,4 4 8 3,3 5 4 10',shi:'6 4 2 1,3 7 1 2'},
  jilbab:{d:'5 3 6 1,4 4 8 2,3 6 1 7,12 6 1 7,4 12 1 2,11 12 1 2,3 13 10 1',hi:'5 4 3 1,3 7 1 3',b:'5 3 6 1,4 4 8 9,3 6 10 7,3 13 10 1',s:'5 3 6 1,4 4 8 2,3 6 4 8,3 13 6 1',shi:'5 4 3 1'},
  cepak:{d:'5 4 6 1,4 5 8 1',hi:'6 4 2 1',b:'5 4 6 1,4 5 8 5',s:'5 4 6 1,4 5 8 1,4 6 3 3',shi:'6 4 2 1'}};
/* parameter tokoh dari penampilan PC (look): rambut atau jilbab, kulit, baju unit, rompi pelayanan, jas POLI/LAB */
const KULIT=['#f8dcc2','#f6cfa6','#f2c69c','#eebf93'];
const acak=(l,n)=>{let v=7;for(const c of String(l.id)+n)v=(v*31+c.charCodeAt(0))%9973;return v/9973};
function dari(l){if(l.T)return l.T;const st=l.st??5,ex=[];
  if(l.gl)ex.push('kacamata');if(acak(l,'l')<.45)ex.push('lanyard');if(st>=3&&acak(l,'b')<.14)ex.push('buncit');if(acak(l,'s')<.3)ex.push('saku');
  const atas=l.vest?{gaya:'rompi',c:'#14b8a6',l:'#eef2ef'}:l.coat?{gaya:'jas',c:'#f2f2ee',d:l.leg||'#3c4a66'}:{gaya:['polo','kemeja','kaos'][Math.floor(acak(l,'a')*3)],c:l.top||'#5a6b9c'};
  /* tanpa jilbab dulu (belum bisa digambar dengan rapi): st 0-3 memakai sanggul atau pendek (rambut panjang ditiadakan). Kulit hanya nada terang. */
  const gaya=st<4?['sanggul','pendek'][Math.floor(acak(l,'j')*2)]:['sanggul','pendek','cepak','keriting'][st-4]||'pendek';
  const T={kulit:KULIT[Math.floor(acak(l,'k')*KULIT.length)],rambut:{gaya,c:l.hr||'#2b1d24'},
    atas,bawah:l.leg||'#2f3a52',sepatu:['#2e2a26','#4a3a30','#1f1c1a','#5a4a3e'][Math.floor(acak(l,'p')*4)],extra:ex};
  try{Object.defineProperty(l,'T',{value:T,enumerable:false,configurable:true})}catch{}return T}
/* kulit memerah makin lama PC menyala, sama dengan wajah lama */
const merah=(sk,red)=>red>0?hex(mix(mix(hx(sk),[226,52,44],Math.min(1,red*.98)),[198,18,30],Math.max(0,(red-.72)*3.5))):sk;
/* satu gambar tokoh. arah: depan/belakang/samping. pose: diri napas kiri kanan duduk bersila lemas dada atas kuda pukul.
   ex: tingkat lelah 0-4 di wajah, tutup: mata terpejam, br: napas 1px */
function gambar(T0,arah,pose,ex,tutup,red,br){
  const T={...T0,kulit:merah(T0.kulit,red)},x=new Set(T.extra||[]),B=[],kc=T.kulit,tc=T.atas.c,lc=T.atas.l||tc,bc=T.bawah,hc=T.rambut.c,perawat=T.atas.gaya=='perawat';
  const turun=pose=='bersila'?3:pose=='lemas'?4:0,naik=(pose=='napas'||br?1:0)+turun,kdy=naik+(pose=='lemas'?1:0),R=RAMBUT[T.rambut.gaya]||RAMBUT.pendek;
  const angkatK=pose=='kiri'?-1:0,angkatR=pose=='kanan'?-1:0,lebar=x.has('buncit'),samping=arah=='samping';
  /* kaki dan pinggul */
  if(!samping){
    if(pose=='bersila')B.push({o:INK,L:[[bc,'5 21 6 1,2 22 12 2'],[gelap(bc,.8),'4 23 8 1,7 22 2 1'],[T.sepatu,'1 23 2 1,13 23 2 1']]});
    else if(pose=='lemas')B.push({o:INK,L:[[bc,'4 22 8 1'],[gelap(bc,.8),'7 22 2 1'],[T.sepatu,'3 23 4 1,9 23 4 1'],[terang(T.sepatu,.35),'3 23 1 1,9 23 1 1']]});
    else{const kaki=(dy,kanan)=>{const m=kanan?cermin:s=>s,duduk=pose=='duduk',L=duduk?[[perawat?kc:bc,m('5 20 2 1')],[T.sepatu,m('4 21 3 1')]]:[[perawat?kc:bc,m('5 20 2 2')],[T.sepatu,m('4 22 3 1')],[terang(T.sepatu,.3),m('4 22 1 1')]];if(perawat)L.push([terang(kc,.2),m('5 20 1 1')]);return {o:INK,L,dy}};
      B.push(kaki(angkatK,false),kaki(angkatR,true));
      B.push({o:INK,L:perawat?[[bc,'5 18 6 1,4 19 8 1'],[gelap(bc,.85),'4 19 8 1,10 18 1 1']]:[[bc,'5 18 6 2'],[gelap(bc,.8),'8 19 1 1']]})}}
  else{const depan=pose=='kiri'?1:pose=='kanan'?-1:0;
    if(pose=='duduk'){const cl=perawat?kc:bc;B.push({o:INK,L:[[cl,'6 19 6 2,11 21 2 1'],[gelap(cl,.85),'6 20 6 1'],[T.sepatu,'11 22 3 1']]},{o:INK,L:[[bc,'5 18 6 2']]})}
    else{const kaki=(a,dy,jauh)=>({o:INK,dy,L:[[jauh?gelap(perawat?kc:bc,.85):(perawat?kc:bc),`${a} 20 2 2`],[jauh?gelap(T.sepatu,.8):T.sepatu,`${a} 22 3 1`]]});
      if(pose=='kuda'||pose=='pukul')B.push(kaki(4,0,true),kaki(9,0,false));else B.push(kaki(7-depan,depan?-1:0,true),kaki(7+depan,0,false));
      B.push({o:INK,L:perawat?[[bc,'6 18 5 1,5 19 7 1'],[gelap(bc,.85),'5 19 7 1']]:[[bc,'6 18 5 2']]})}}
  /* jas: ekor jas di samping pinggul */
  if(T.atas.gaya=='jas'&&!samping&&!turun)B.push({o:INK,L:[[tc,'3 18 2 2,11 18 2 2'],[gelap(tc,.85),'11 18 2 2']]});
  /* lengan dan badan */
  if(!samping){
    const ayun=arah=='belakang'?0:pose=='kiri'?1:pose=='kanan'?-1:0;
    const lengan=(kanan,dy)=>{const m=kanan?cermin:s=>s,x0=lebar?2:3;let L;
      if(pose=='atas')L=[[lc,m('2 12 2 2')],[kc,m('2 2 2 10')],[gelap(kc,.85),m('3 3 1 8')]];
      else if(pose=='dada')L=[[lc,m(`${x0-1} 13 2 2`)],[kc,m(`${x0-1} 10 2 3`)]];
      else if(pose=='lemas')L=[[lc,m(`${x0} 13 2 2`)],[kc,m(`${x0} 15 2 3`)],[gelap(lc,.85),m(`${x0} 14 2 1`)]];
      else L=[[lc,m(`${x0} 13 2 2`)],[kc,m(`${x0} 15 2 2`)],[gelap(lc,.85),m(`${x0} 14 2 1`)]];
      return {o:INK,L,dy:dy+(pose=='atas'||pose=='dada'?0:naik)}};
    B.push(lengan(false,-ayun),lengan(true,ayun));
    const badan=[[tc,lebar?'5 13 6 1,4 14 8 4':'5 13 6 5'],[terang(tc,.2),'5 13 1 4'],[gelap(tc,.82),lebar?'11 14 1 4':'10 14 1 4']];
    if(arah=='depan'){const g=T.atas.gaya;
      if(g=='polo')badan.push([terang(tc,.3),'6 13 1 1,9 13 1 1'],[gelap(tc,.7),'8 13 1 2']);
      if(g=='perawat')badan.push([terang(tc,.5),'6 13 4 1'],['#f4f1d8','9 14 1 1']);
      if(g=='kaos')badan.push([gelap(tc,.75),'7 13 2 1']);
      if(g=='kemeja')badan.push([terang(tc,.25),'6 13 1 1,9 13 1 1'],[gelap(tc,.7),'8 14 1 3']);
      if(g=='rompi')badan.push([lc,'7 13 2 1'],[gelap(tc,.75),'7 14 2 3'],[lc,'7 14 1 3']);
      if(g=='jas')badan.push([T.atas.d,'7 13 2 5'],[terang(T.atas.d,.3),'7 13 1 1'],[gelap(tc,.8),'6 13 1 5,9 13 1 5']);
      if(x.has('saku'))badan.push([gelap(tc,.75),'6 14 2 1'],['#c98a4b','6 13 1 1']);
      if(x.has('lanyard'))badan.push(['#5b86b0','6 13 1 3,9 13 1 3'],['#f4f1d8','7 16 2 2'],['#5b86b0','7 16 2 1'])}
    B.push({o:INK,L:badan,dy:naik})}
  else{
    if(pose=='kuda'||pose=='pukul')B.push({o:INK,dy:naik,L:[[gelap(lc,.8),'6 12 2 2'],[gelap(kc,.85),'7 10 2 2']]});
    B.push({o:INK,L:[[tc,lebar?'6 13 5 1,5 14 7 4':'6 13 5 5'],[terang(tc,.2),'6 13 1 4'],...(x.has('lanyard')?[['#5b86b0','9 13 1 3'],['#f4f1d8','10 15 1 2']]:[])],dy:naik});
    if(pose=='kuda')B.push({o:INK,dy:naik,L:[[lc,'9 13 2 2'],[kc,'10 10 2 3']]});
    else if(pose=='pukul')B.push({o:INK,dy:naik,L:[[lc,'9 13 4 2'],[kc,'13 12 2 3'],[gelap(lc,.85),'9 14 4 1']]});
    else{const ayun=pose=='kiri'?-1:pose=='kanan'||pose=='duduk'?1:0;B.push({o:INK,L:[[lc,`${7+ayun} 13 2 2`],[kc,`${7+ayun} 15 2 2`],[gelap(lc,.85),`${7+ayun} 14 2 1`]],dy:naik})}}
  /* kepala dan rambut */
  B.push({o:INK,L:samping?[[kc,'5 5 6 1,4 6 8 6,5 12 6 1,12 8 1 2'],[gelap(kc,.88),'5 11 4 1']]:[[kc,'5 5 6 1,4 6 8 6,5 12 6 1,3 8 1 2,12 8 1 2'],[gelap(kc,.88),'5 12 6 1']],dy:kdy});
  const ho=gelap(hc,.55);
  if(arah=='depan')B.push({o:ho,L:[[hc,R.d],[terang(hc,.25),R.hi]],dy:kdy});
  else if(arah=='belakang')B.push({o:ho,L:[[hc,R.b],[terang(hc,.25),R.hi.split(',')[0]]],dy:kdy});
  else B.push({o:ho,L:[[hc,R.s],[terang(hc,.25),R.shi]],dy:kdy});
  /* wajah: mata, pipi, mulut; makin lelah mata makin sayu dan mulut terbuka */
  if(arah=='depan'){const W=[],tt=tutup||ex>=4;
    if(x.has('kacamata'))W.push(['#cfe3ea','6 8 2 2,8 8 2 2']);
    if(tt)W.push([MATA,'5 9 2 1,9 9 2 1']);else if(ex>=2)W.push([MATA,'6 9 1 1,9 9 1 1'],[gelap(kc,.8),'6 10 1 1,9 10 1 1']);else W.push([MATA,'6 8 1 2,9 8 1 2']);
    if(ex<2&&!tutup)W.push([PIPI,'5 10 1 1,10 10 1 1']);
    W.push(ex>=3?['#5a1a20','7 11 2 2']:[MULUT,'7 11 2 1']);if(ex>=3)W.push(['#ff9aa0','7 12 2 1']);
    if(x.has('kacamata'))W.push(['#5a4a40','5 8 1 1,10 8 1 1']);
    if(ex>=4)W.push(['#bfeaff','12 5 1 2']);
    B.push({L:W,dy:kdy})}
  else if(samping){const W=[];
    if(x.has('kacamata'))W.push(['#dfe9ee','9 8 3 2']);
    W.push(tutup||ex>=4?[MATA,'10 9 2 1']:ex>=2?[MATA,'10 9 1 1']:[MATA,'10 8 1 2']);
    if(ex<2&&!tutup)W.push([PIPI,'10 10 1 1']);W.push(ex>=3?['#5a1a20','11 11 1 2']:[MULUT,'11 11 1 1']);
    B.push({L:W,dy:kdy})}
  return {w:16,h:24,B}}
/* kanvas: bingkai 18x26 (pad 1 untuk outline), disimpan K kali. ax, ay = titik kaki; ox, oy = geser yang dipakai pemanggil lama */
const kanvas=(w,h)=>{const c=cnv(w*K,h*K),x=c.getContext('2d');x.imageSmoothingEnabled=false;x.scale(K,K);return [c,x]};
const pasang=(c,w,h,ax,ay,ox,oy)=>Object.assign(c,{dw:w*SC,dh:h*SC,ax:ax*SC,ay,ox,oy});
function bingkai(T,arah,pose,ex,tutup,red,br){const [c,x]=kanvas(18,26);lukis(x,gambar(T,arah,pose,ex,tutup,red,br),1,1);return c}
const berdiri=c=>pasang(c,18,26,9,25*SC,12,30);
const JALAN=['diri','kiri','diri','kanan','napas'],ARAH={f:'depan',d:'depan',b:'belakang',s:'samping'};
/* fr 0-3 langkah (0 = diam), 4 = bernapas */
const person=(l,view,fr,red,ex,shut)=>memo(['t',l.id,view,fr,red,ex,shut].join(),()=>berdiri(bingkai(dari(l),ARAH[view]||'depan',JALAN[fr]||'diri',ex,shut,red,0)));
/* c duduk di kursi, s bersila terpejam, x terduduk lemas, h barbel di dada, u barbel di atas kepala, p0 kuda-kuda, p1 memukul */
const POSE={c:['depan','duduk'],s:['depan','bersila'],x:['depan','lemas'],h:['depan','dada'],u:['depan','atas'],p0:['samping','kuda'],p1:['samping','pukul']};
const pose=(l,k,red,ex,shut,br)=>memo(['tp',l.id,k,red,ex,shut,br].join(),()=>{const [a,p]=POSE[k]||POSE.c;return berdiri(bingkai(dari(l),a,p,ex,shut,red,br&&(k=='s'||k=='x')?1:0))});
/* rebah mendatar, kepala di kiri: tokoh diputar seperempat putaran; bag = warna sleeping bag */
/* sleeping bag mumi, kepala di kiri: tudung melingkari wajah, badan bergaris jahitan, ritsleting di sisi atas, ujung kaki membulat.
   br: kantong mengembang 1px saat bernapas */
function kantong(l,bag,br){const f=bingkai(dari(l),'depan','diri',0,true,0,0),[c,x]=kanvas(30,18),d=gelap(bag,.78),dd=gelap(bag,.62),t=terang(bag,.3),y=3-br,h=13+br;
  x.save();x.beginPath();x.rect(0,0,14,18);x.clip();x.translate(0,18);x.rotate(-Math.PI/2);x.drawImage(f,0,0,18,26);x.restore();
  lukis(x,{w:30,h:18,B:[{o:INK,L:[[bag,`13 ${y} 15 ${h},28 ${y+1} 1 ${h-2}`],[t,`13 ${y} 15 1`],[d,`13 15 16 1,28 ${y+1} 1 ${h-2},16 ${y+1} 1 ${h-2},20 ${y+1} 1 ${h-2},24 ${y+1} 1 ${h-2}`],
      ['#e4e8ec',`14 ${y+2} 13 1`],['#9aa3ad',`14 ${y+3} 1 1`]]},
    {o:INK,L:[[bag,'4 3 10 3,4 14 10 2,2 5 4 10,3 4 2 1,3 14 2 1'],[t,'5 3 7 1,2 6 1 6'],[d,'6 5 7 1,5 6 1 8,6 14 7 1'],[dd,'13 3 1 3,13 14 1 2']]}]},0,0);
  return c}
/* rebah mendatar, kepala di kiri: tokoh diputar seperempat putaran; dengan bag = di dalam sleeping bag */
const lying=(l,red,ex,bag,br)=>memo(['tl',l.id,red,ex,bag,br].join(),()=>{if(bag)return pasang(kantong(l,bag,br),30,18,15,6+9*SC,21,17);
  const f=bingkai(dari(l),'depan','diri',ex,ex>=4,red,0),[c,x]=kanvas(30,18);
  x.save();x.translate(0,18);x.rotate(-Math.PI/2);x.drawImage(f,0,0,18,26);x.restore();
  return pasang(c,30,18,15,6+9*SC,21,17)});
/* sleeping bag tegak: kantong yang sama diputar, kepala di atas */
const bagV=(l,bag,br)=>memo(['tv',l.id,bag,br].join(),()=>{const k=kantong(l,bag,br),[c,x]=kanvas(18,30);x.translate(18,0);x.rotate(Math.PI/2);x.drawImage(k,0,0,30,18);
  return pasang(c,18,30,9,36,11,36)});
/* potret untuk panel: kepala dan bahu dari tokoh menghadap depan */
const faceUrl=(l,v,sleep)=>memo('u'+[l.id,Math.round(redOf(v)*12),Math.floor(v),sleep].join(),()=>{const r=Math.round(redOf(v)*12)/12,f=bingkai(dari(l),'depan','diri',Math.floor(v),!!sleep,r,0),c=cnv(16,16),x=c.getContext('2d');x.imageSmoothingEnabled=false;
  x.drawImage(f,1*K,1*K,16*K,16*K,0,0,16,16);if(v>=2&&!sleep&&v<4){x.fillStyle='#bfeaff';x.fillRect(13,4,1,2)}return c.toDataURL()});
return {person,pose,lying,bagV,faceUrl,dari}})();
const {person,pose,lying,bagV,faceUrl}=TK;

/* wajah di halaman biasa: <img data-mac data-name data-role data-up>, data-up = jam menyala, kosong bila mati */
for(const i of document.querySelectorAll('img[data-mac]')){const d=i.dataset,p={i:face(d.mac),name:d.name,role:d.role},u=d.up===''?null:+d.up;i.src=faceUrl(look(p),tired(p,u),u==null)}
for(const i of document.querySelectorAll('img[data-logo]'))i.src=faceUrl({id:'G',sk:SK[0],hr:HR[1],st:0,hj:'#ffcb52',gl:false,top:'#3f7fc1',leg:'#24374f'},0);
