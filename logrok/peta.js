/* Peta LOG-ROK digambar lewat kode. Satuan = piksel peta 1493x640; titik (x,y) sebuah benda = tengah alasnya.
   Menambah, memindah, atau menghapus benda: ubah daftar BENDA. Urutan depan-belakang dihitung dari y. */
const PETA=(()=>{
const W=1493,H=640,M=x=>676-x; // M: cermin taman kiri ke taman kanan
let c,mask,polos=0,diam=0; // polos: tanpa bayangan (siluet); diam: api ikut digambar
const rng=s=>{s=(Math.round(s*97)*2654435761)>>>0||1;return()=>((s^=s<<13,s^=s>>>17,s^=s<<5,s>>>=0)/4294967296)};
const pick=(r,a)=>a[r()*a.length|0];
const mix=(a,b,t)=>{const f=h=>[1,3,5].map(i=>parseInt(h.slice(i,i+2),16)),A=f(a),B=f(b);t=Math.max(0,Math.min(1,t));return '#'+A.map((v,i)=>Math.round(v+(B[i]-v)*t).toString(16).padStart(2,'0')).join('')};
const R=(x,y,w,h,f)=>{c.fillStyle=f;c.fillRect(x,y,w,h)};
const path=(p,close=1)=>{c.beginPath();p.forEach(a=>c.lineTo(a[0],a[1]));if(close)c.closePath()};
const P=(p,f,s,w=1)=>{path(p);if(f){c.fillStyle=f;c.fill()}if(s){c.strokeStyle=s;c.lineWidth=w;c.lineJoin='round';c.stroke()}};
const Ln=(p,s,w=1)=>{path(p,0);c.strokeStyle=s;c.lineWidth=w;c.lineJoin=c.lineCap='round';c.stroke()};
const E=(x,y,a,b,f,s,w=1)=>{c.beginPath();c.ellipse(x,y,a,b,0,0,7);if(f){c.fillStyle=f;c.fill()}if(s){c.strokeStyle=s;c.lineWidth=w;c.stroke()}};
const RR=(x,y,w,h,d,f,s,l=1)=>{c.beginPath();c.roundRect(x,y,w,h,d);if(f){c.fillStyle=f;c.fill()}if(s){c.strokeStyle=s;c.lineWidth=l;c.stroke()}};
const B=(x,y,w,h,f,s='#2b2f3a',l=1)=>{R(x-l,y-l,w+2*l,h+2*l,s);R(x,y,w,h,f)};
const clip=(f,g)=>{c.save();f();c.clip();g();c.restore()};
const along=(p,st,f)=>{let d=0;for(let i=1;i<p.length;i++){const [a,b]=p[i-1],[x,y]=p[i],l=Math.hypot(x-a,y-b);if(!l)continue;for(;d<l;d+=st)f(a+(x-a)*d/l,b+(y-b)*d/l,(x-a)/l,(y-b)/l);d-=l}};
const mulus=(p,n=2,close=1)=>{for(;n--;){const q=[];for(let i=0;i<p.length-(close?0:1);i++){const a=p[i],b=p[(i+1)%p.length];q.push([a[0]*.75+b[0]*.25,a[1]*.75+b[1]*.25],[a[0]*.25+b[0]*.75,a[1]*.25+b[1]*.75])}if(!close){q.unshift(p[0]);q.push(p.at(-1))}p=q}return p};
const didalam=(p,x,y)=>{let o=0;for(let i=0,j=p.length-1;i<p.length;j=i++){const [a,b]=p[i],[d,e]=p[j];if((b>y)!=(e>y)&&x<(d-a)*(y-b)/(e-b)+a)o^=1}return o};
const diTanah=(x,y)=>{x|=0;y|=0;return x>=0&&y>=0&&x<W&&y<H&&mask[(y*W+x)*4+3]>0};
const bintik=(x,y,w,h,n,cols,r,a=1.6,b=1)=>{for(;n>0;n--){c.fillStyle=pick(r,cols);c.fillRect(x+r()*w,y+r()*h,a*(.6+r()*.8),b*(.7+r()*.6))}};

/* ---------- bidang: tanah kemah, sungai, tebing, tajuk hutan ---------- */
const TANAH=mulus([[866,122],[883,124],[886,134],[912,138],[925,150],[955,149],[961,142],[980,134],[1014,136],[1033,133],[1050,140],[1062,155],[1061,172],[1064,188],[1081,193],[1088,201],[1103,203],[1115,210],[1146,209],[1159,213],[1176,221],[1183,232],[1207,233],[1227,228],[1236,219],[1251,219],[1255,206],[1274,198],[1274,187],[1268,178],[1268,159],[1285,149],[1311,140],[1340,145],[1367,155],[1368,164],[1361,174],[1361,182],[1369,192],[1360,196],[1320,198],[1303,204],[1296,218],[1282,218],[1273,224],[1255,224],[1229,244],[1207,245],[1198,249],[1189,281],[1195,292],[1209,297],[1218,310],[1228,324],[1228,342],[1206,350],[1199,360],[1185,366],[1170,374],[1172,394],[1166,399],[1166,416],[1159,423],[1161,436],[1181,444],[1191,461],[1211,463],[1221,475],[1260,476],[1271,481],[1275,493],[1306,492],[1321,488],[1356,491],[1359,503],[1373,509],[1380,520],[1379,535],[1362,552],[1321,555],[1293,550],[1277,543],[1275,506],[1264,503],[1250,490],[1200,491],[1188,484],[1178,461],[1149,452],[1135,452],[1117,458],[1112,469],[1098,471],[1088,481],[1070,484],[1039,478],[1012,481],[991,494],[987,504],[977,512],[979,522],[992,525],[1002,532],[1012,532],[1028,521],[1074,524],[1085,539],[1106,556],[1100,572],[1076,584],[1033,584],[1000,566],[984,552],[966,528],[945,528],[919,532],[898,525],[881,540],[836,538],[836,518],[859,515],[868,509],[892,514],[940,513],[964,502],[970,483],[987,473],[987,454],[975,449],[950,449],[946,438],[964,436],[958,424],[962,404],[984,396],[1010,402],[1016,416],[1000,428],[1005,439],[1006,455],[1020,463],[1048,462],[1061,468],[1081,465],[1096,455],[1115,455],[1119,437],[1138,425],[1139,412],[1149,402],[1149,386],[1137,371],[1108,356],[1104,345],[1092,338],[1094,326],[1107,322],[1108,311],[1114,299],[1128,292],[1132,284],[1163,278],[1169,259],[1175,251],[1175,242],[1166,233],[1114,221],[1088,221],[1077,215],[1067,199],[1046,199],[1033,205],[1011,203],[995,206],[987,213],[990,232],[978,246],[973,270],[962,272],[958,278],[961,290],[959,303],[945,312],[938,323],[923,324],[905,344],[874,346],[870,351],[825,346],[825,328],[854,324],[863,319],[896,325],[913,310],[936,301],[941,294],[941,277],[933,269],[932,257],[968,235],[968,209],[973,204],[972,193],[956,179],[939,169],[909,167],[901,151],[867,151],[849,146],[844,140],[825,140],[826,126],[859,127]],2).map(([x,y])=>[x+Math.sin(y*.9+x*.5)*1.1+Math.sin(x*.31)*.9,y+Math.sin(x*.8-y*.4)*1.1+Math.sin(y*.37)*.9]);
const KIRI=[[707,-9],[707,46],[704,56],[696,60],[697,72],[708,80],[716,88],[719,101],[722,150],[724,180],[728,194],[728,232],[719,244],[711,250],[707,263],[707,293],[711,304],[713,330],[713,389],[721,394],[728,402],[730,437],[727,457],[711,468],[706,477],[708,502],[708,560],[709,584],[727,592],[729,605],[728,649]],
  KANAN=[[772,-9],[773,61],[780,70],[793,77],[799,86],[799,150],[799,185],[798,214],[788,220],[780,231],[780,262],[789,270],[792,279],[804,282],[803,300],[800,330],[800,417],[807,423],[808,434],[815,437],[815,451],[802,461],[800,491],[797,520],[800,564],[800,615],[808,617],[815,624],[815,649]];
const TEBING=[[[794,-4],[797,18],[812,28],[817,42],[812,52]],[[824,-4],[828,18],[842,26],[862,30],[880,42],[884,56],[878,70]],[[697,174],[696,190],[680,200],[676,216],[672,232]],[[822,160],[820,186],[832,204],[848,214],[860,226],[864,238]],[[825,364],[832,374],[842,382],[842,400],[846,420],[838,440]],[[822,570],[822,588],[836,596],[852,604],[860,618],[860,646]],[[684,560],[684,574],[672,586],[688,600],[691,644]]];
const TAJUK=[[[872,-30],[700,-400],[1900,-400],[1900,274],[1523,270],[1392,267],[1384,257],[1400,243],[1425,227],[1446,221],[1468,195],[1473,176],[1474,119],[1468,92],[1447,78],[1442,60],[1427,48],[1410,46],[1400,34],[1377,23],[1288,21],[1280,39],[1247,41],[1240,60],[1220,60],[1217,78],[1182,85],[1153,73],[1141,51],[1127,51],[1100,42],[1090,25],[1014,23],[977,19],[961,26],[931,18],[911,22],[896,8],[878,6]],
  [[1350,331],[1362,332],[1397,369],[1449,368],[1462,355],[1523,354],[1900,350],[1900,1000],[1262,1000],[1262,670],[1268,627],[1289,612],[1309,600],[1323,600],[1357,620],[1393,613],[1408,603],[1412,591],[1429,580],[1434,567],[1448,566],[1477,530],[1470,491],[1475,459],[1468,451],[1462,429],[1449,426],[1440,412],[1420,411],[1410,394],[1381,391],[1368,380],[1341,383],[1305,378],[1292,363],[1292,354],[1309,335]],
  [[1020,670],[1024,640],[1043,624],[1069,624],[1084,640],[1092,670]]].map(p=>mulus(p,2));
/* pelataran dan petak rumput taman (sebelah kiri; kanan dicerminkan) */
const KEBUN=[[[68,361],[158,361],[158,397],[127,397],[127,421],[68,421]],[[195,361],[306,361],[306,421],[227,421],[227,397],[195,397]],[[68,446],[127,446],[127,468],[158,468],[158,505],[68,505]],[[227,446],[306,446],[306,505],[195,505],[195,468],[227,468]],[[68,545],[158,545],[158,586],[68,586]],[[195,545],[306,545],[306,586],[195,586]],
  [[69,82],[96,82],[96,280],[142,280],[142,314],[69,314]],[[188,280],[262,280],[262,314],[188,314]],[[236,76],[304,76],[304,94],[236,94]]].flatMap(p=>[p,p.map(a=>[M(a[0]),a[1]])]);
const JALAN=[[39,43,598,573],[306,-9,65,660],[-9,313,708,44],[10,411,40,78],[630,117,70,39],[630,505,60,43]];

function rumput(){const r=rng(11);
  R(0,0,W,H,'#5a9340');bintik(0,0,W,H,52000,['#4f8236','#629743','#669c45','#52873a','#6ea34b'],r,1.7,1);
  c.save();c.lineJoin='round';for(const p of TAJUK)for(let w=170;w>20;w-=10){path(p);c.strokeStyle='rgba(16,62,58,.085)';c.lineWidth=w;c.stroke()}c.restore();
  for(const [x,y,a,b] of [[1015,72,160,28],[1330,78,120,30],[1450,325,70,34],[1380,425,90,34],[1030,372,60,18],[900,425,60,50],[1180,180,50,26],[1190,600,90,44],[1310,290,80,30],[925,640,90,22],[1090,612,80,24]])for(let i=0;i<7;i++){c.globalAlpha=.07;E(x,y,a*(1-i*.09),b*(1-i*.09),'#123f38')}c.globalAlpha=1;
  for(let i=0;i<9000;i++)R(830+r()*663,r()*H,1.7,1,r()<.5?'rgba(120,180,90,.3)':'rgba(18,60,40,.3)');
  for(let i=0;i<360;i++){const x=i<40?640+r()*60:815+r()*640,y=r()*H,k=pick(r,['#3b7434','#79ad52','#2f6636']);for(let j=-2;j<3;j++)Ln([[x+j*1.5,y],[x+j*2.3,y-3-r()*3]],k,.9)}
  for(let i=0;i<85;i++){const x=i<26?645+r()*55:820+r()*600,y=r()*H,k=pick(r,['#ffffff','#f5f3df','#ffe682','#cfe0ff']);for(let j=0;j<3+r()*4;j++){const a=x+r()*12,b=y+r()*8;R(a-.8,b,2.6,1,k);R(a,b-.8,1,2.6,k)}}}
function sungai(){const r=rng(3),kl=mulus(KIRI,2,0),kn=mulus(KANAN,2,0),p=[...kl,...[...kn].reverse()];
  const tebing=(l,s,w=9)=>{const f=r()*9,lb=(x,y)=>w*(.72+.38*Math.sin(y*.083+f)+.2*Math.sin(x*.21+y*.19)),q=[];along(l,2,(x,y)=>q.push([x,y,Math.max(3,lb(x,y))]));const n=q.length;if(w<9)q.forEach((e,i)=>e[2]*=Math.min(1,.35+Math.min(i,n-i)/14));
    for(const [k,t,o] of [['#476f35',3.2,1.5],['#35261d',1.4,1],['#6f5237',0,0]]){for(const [x,y,v] of q)E(x+s*v*.5,y+o,v*.5+t,2.6+t*.7,k)}
    for(let i=0;i<n;i++){const [x,y,v]=q[i];if(r()<.62){const X=x+s*r()*v,e=1.5+r()*2,h=1.4+r()*1.7,k=pick(r,['#8a6945','#765739','#9b7850','#64492f','#84643f']);RR(X-e-.5,y-h-.2,e*2+1,h*2+1,1.6,'#3f2d20');RR(X-e,y-h,e*2,h*2-.3,1.4,k);R(X-e*.7,y-h+.2,e*1.2,.9,mix(k,'#e8c792',.35))}}
    for(const [x,y,v] of q)if(r()<.75)R(x+s*(v+r()*2.4)-1.2,y+(r()-.5)*3,2.4,1.8,pick(r,['#7fab50','#9ea356','#6b9945','#5c8f40']))};
  tebing(kl,-1);tebing(kn,1);for(const l of TEBING)tebing(mulus(l,2,0),1,7);
  path(p);c.fillStyle='#37718a';c.fill();
  clip(()=>path(p),()=>{const g=c.createLinearGradient(705,0,815,0);for(const [o,k] of [[0,'rgba(90,150,165,.35)'],[.35,'rgba(30,85,115,.2)'],[.7,'rgba(30,85,115,.2)'],[1,'rgba(90,150,165,.35)']])g.addColorStop(o,k);R(690,0,130,H,g);
    for(let i=0;i<2600;i++)R(690+r()*130,r()*H,2+r()*5,1,pick(r,['#2f667e','#41809a','#2c6079','#4b8ba3']));
    for(let i=0;i<330;i++){const x=690+r()*130,y=r()*H,w=2+r()*5;R(x,y,w,1,'#86b9c8');if(r()<.5)R(x+w-1,y-1,2.4,1,'#a9d2db')}
    for(const l of [kl,kn]){Ln(l,'#1f5068',5);Ln(l,'#8fc3cf',2.6);along(l,5,(x,y)=>{if(r()<.6)R(x-3+r()*6,y,3,1,'#d5eef0')})}
    for(const [y,h] of [[160,32],[355,20],[550,29]])R(690,y,130,h,'rgba(16,50,74,.55)')});
  for(const [x,y,w] of [[713,259,13],[789,284,12],[807,432,13],[797,447,8],[718,473,10],[726,591,9],[797,619,13],[701,202,12],[688,218,10],[684,226,8],[810,229,12],[815,238,9],[703,56,8]])D.batu(x,y,w)}
function tanah(){const r=rng(21),p=TANAH;path(p);c.lineJoin='round';for(const [k,w] of [['#3f7033',11],['#6f6238',8.4],['#a98a5a',6]]){c.strokeStyle=k;c.lineWidth=w;c.stroke()}c.fillStyle='#a98a5a';c.fill();
  along([...p,p[0]],2.2,(x,y,a,b)=>{const d=3.2+r()*1.8;for(const s of [1,-1]){const X=x+b*d*s,Y=y-a*d*s;if(!diTanah(X,Y))R(X-1,Y-1,2,2+r()*1.4,pick(r,['#5c9140','#6a9d48','#4c7f38','#7b6b40']))}});
  clip(()=>path(p),()=>{for(let i=0;i<9000;i++)R(825+r()*560,115+r()*475,2+r()*2,1,pick(r,['#b39463','#a08151','#b89a6a','#9a7b4d','#ad8e5e']));
    for(let i=0;i<480;i++){const x=830+r()*555,y=118+r()*470;R(x,y,3+r()*3,1.6,'#8d7046');R(x,y-.8,2+r()*2,.9,'#c9ad7c')}
    c.globalAlpha=.4;for(let i=0;i<50;i++)E(830+r()*555,118+r()*470,5+r()*4,2,'#80764a');c.globalAlpha=1})}
function pelataran(){const r=rng(5),all=f=>JALAN.forEach(a=>f(...a));
  all((x,y,w,h)=>R(x-4.5,y-4.5,w+9,h+9,'#5c5d52'));all((x,y,w,h)=>R(x-3.5,y-3.5,w+7,h+7,'#bcb8ab'));all((x,y,w,h)=>R(x-.7,y-.7,w+1.4,h+1.4,'#77766a'));
  clip(()=>{c.beginPath();all((x,y,w,h)=>c.rect(x,y,w,h))},()=>{R(0,0,700,H,'#878474');
    for(let y=-1,k=0;y<H;y+=5.25,k++)for(let x=-14+(k%2)*6.2,w;x<700;x+=w){w=12.4+(r()<.2?r()*3-1.5:0);R(x,y,w-.9,4.4,pick(r,['#aaa597','#aea99c','#b2ada0','#a5a092','#b6b1a5','#a8a395']));R(x,y,w-.9,.8,'rgba(255,252,240,.16)')}
    bintik(0,0,700,H,9000,['rgba(90,88,74,.18)','rgba(255,255,245,.14)'],r,1.6,1);
    const A=(X,Y)=>Math.hypot((X-176)/54,(Y-424)/44)<1||(X>160&&X<194&&(Y>355&&Y<512||Y>540&&Y<590))||(Y>424&&Y<444&&X>70&&X<304);
    for(const m of [x=>x,M])for(let z=0;z<2;z++)for(let y=352,k=0;y<592;y+=4.6,k++)for(let x=66;x<308;x+=5.6){const X=x+(r()-.5)*2+(k%2)*2.8,Y=y+(r()-.5)*1.4;if(A(X,Y))z?E(m(X),Y,2.5+r()*.5,1.9+r()*.3,pick(r,['#aca799','#b4afa2','#a39e90','#b0ab9e'])):R(m(X)-3.4,Y-2.9,6.8,5.8,'#8d8a7b')}});
  for(const p of KEBUN){c.lineJoin='miter';path(p);c.strokeStyle='#5c5d52';c.lineWidth=2;c.stroke();c.fillStyle='#558a39';c.fill();
    clip(()=>path(p),()=>{const xs=p.map(a=>a[0]),ys=p.map(a=>a[1]),x=Math.min(...xs),y=Math.min(...ys),w=Math.max(...xs)-x,h=Math.max(...ys)-y;bintik(x,y,w,h,w*h/6,['#4c7f34','#649a43','#70a64c'],r);path(p);c.strokeStyle='#4a5c35';c.lineWidth=8;c.stroke();c.strokeStyle='#bcb8ab';c.lineWidth=6;c.stroke()})}}
function tajuk(){const r=rng(77);
  const daun=(x,y,a,l,k)=>{const u=Math.cos(a),v=Math.sin(a);P([[x-u*l,y-v*l],[x-v*l*.42,y+u*l*.42],[x+u*l,y+v*l],[x+v*l*.42,y-u*l*.42]],k)};
  for(const p of TAJUK){along([...p,p[0]],6,(x,y)=>E(x+(r()-.5)*8,y+(r()-.5)*8,12+r()*5,10+r()*4,'#153a2d'));path(p);c.fillStyle='#16362b';c.fill()}
  // rumpun daun di tepi: yang terluar paling terang, ke dalam menggelap
  for(const p of TAJUK){const L=[...p,p[0]],a0=p.reduce((s,a,i)=>{const b=p[(i+1)%p.length];return s+a[0]*b[1]-b[0]*a[1]},0)>0?1:-1,G=[];
    along(L,1.15,(x,y,a,b)=>{const u=r(),d=-9+u*26,X=x+b*d*a0+(r()-.5)*5,Y=y-a*d*a0+(r()-.5)*5;if(X>-20&&X<W+20&&Y>-20&&Y<H+20)G.push([u,X,Y])});
    for(const [u,X,Y] of G)if(u>.35)E(X,Y+2,6.5,5.5,'rgba(17,52,44,.55)');
    G.sort((m,n)=>m[0]-n[0]+(r()-.5)*.5);
    for(const [u,X,Y] of G){const t=.1+r()*.25+u*.75;for(let i=0;i<7;i++){const q=r()*6.283,e=Math.sqrt(r())*6,k=t-(Math.sin(q)*e>1?.3:0)+(r()-.5)*.3;daun(X+Math.cos(q)*e,Y+Math.sin(q)*e*.8,.5+r()*2.1,1.5+r()*1.2,k<.25?'#1b4534':k<.45?'#235a3e':k<.62?'#2f7048':k<.82?'#43914f':k<.97?'#60ad5c':'#92d07c')}}}
  for(let i=0;i<120;i++){const x=900+r()*593,y=r()*H;if(TAJUK.some(p=>didalam(p,x,y)))for(let j=0;j<5;j++)daun(x+(r()-.5)*7,y+(r()-.5)*7,r()*3.14,2,pick(r,['#235a3f','#2f7048','#1f4d38','#43885a']))}}
function semakHutan(){const r=rng(31);for(const p of TAJUK)along([...p,p[0]],12,(x,y,a,b)=>{const d=24+r()*18,s=didalam(p,x+b*8,y-a*8)?-1:1,X=x+b*d*s,Y=y-a*d*s;if(X<890||X>W||Y<20||Y>H||diTanah(X,Y)||r()<.45)return;c.globalAlpha=.75;rimbun(X,Y,7+r()*6,5+r()*4,X|0,['#12393a','#174640','#1e5645','#2a694d','#3a7d55'],'#113632');c.globalAlpha=1})}
/* ---------- cara menggambar tiap jenis benda ---------- */
/* kabel lampion: titik ke-t di sepanjang kabel, dan letak tiap lampunya */
const lengkung=(x,y,x2,y2)=>{const a=Math.max(5,Math.abs(x2-x)*.16);return t=>[x+(x2-x)*t,y+(y2-y)*t+a*2.4*t*(1-t)]},bohlam=(x,y,x2,y2,n=4)=>[...Array(n)].map((_,i)=>{const [a,b]=lengkung(x,y,x2,y2)((i+1)/(n+1));return [a,b+2]});
const DAUN=['#17502a','#25692d','#3b8836','#58a442','#7cc158'];
const bayang=(x,y,a,b=a*.42,al=.34)=>{if(polos)return;c.save();c.globalAlpha=al;const r=rng(x*7+y);E(x,y,a,b,'#173f25');for(let i=0;i<a*1.6;i++){const t=r()*6.283;R(x+Math.cos(t)*a*(.94+r()*.12)-1,y+Math.sin(t)*b*(.9+r()*.2),2,1.2,'#173f25')}c.restore()};
/* bulatan daun: gumpalan kecil dari tepi dan dari bawah ke atas; tiap gumpalan terang di atas, gelap di bawah */
function rimbun(cx,cy,rx,ry,seed,pal=DAUN,ink='#12351f',kotak=0){const r=rng(seed+7),m=Math.min(rx,ry),g=Math.max(2.5,Math.min(5.6,m*.31)),L=[],e=kotak?.45:1;
  const at=v=>{v=Math.max(0,Math.min(3.999,v*4));return mix(pal[v|0],pal[(v|0)+1],v%1)},tp=(a,s)=>{const u=Math.cos(a),v=Math.sin(a);return [cx+Math.sign(u)*Math.abs(u)**e*(rx-g*.75)*s*(v<0?1-.1*v*v:1),cy+Math.sign(v)*Math.abs(v)**e*(ry-g*.6)*s]};
  const n=Math.max(8,Math.round((rx+ry)*3.14/(g*1.55)));for(let i=0;i<n;i++)L.push([...tp(i/n*6.283+r()*.2,1),g*(.9+r()*.3)]);
  for(let y=cy+ry*.7;y>cy-ry*.8;y-=g*1.02){const w=kotak?rx-g:(rx-g*.7)*Math.sqrt(Math.max(.02,1-((y-cy)/ry)**2));for(let x=cx-w+r()*g;x<=cx+w;x+=g*1.55)L.push([x+(r()-.5)*g*.6,y+(r()-.5)*g*.6,g*(.9+r()*.35)])}
  for(const [x,y,q] of L)E(x,y,q*1.15+1.1,q+1.1,ink);E(cx,cy,rx*.8,ry*.8,pal[0]);L.sort((a,b)=>b[1]-a[1]);
  for(const [x,y,q] of L){const t=.52-(y-cy)/ry*.46-(x-cx)/rx*.12+(r()-.5)*.1;E(x,y+q*.12,q*1.15,q,at(t-.3));E(x-q*.08,y-q*.16,q*1,q*.74,at(t-.04));
    for(let i=0;i<3+q*q*.8;i++){const a=r()*6.283,d=Math.sqrt(r())*q,dy=Math.sin(a)*d*.85;R(x+Math.cos(a)*d*1.05-.7,y+dy-.5,1.5,1.1,at(t+(dy<-q*.12?.16:dy<q*.35?.02:-.26)+(r()-.5)*.14))}}}
function batang(x,y,w,h,a='#4a2b1e',b='#7b4a30',k='#a0683f'){const p=[[x-w*.5,y-h],[x-w*.46,y-h*.35],[x-w*1.05,y],[x-w*.4,y-w*.12],[x-w*.1,y+w*.22],[x+w*.3,y-w*.1],[x+w*1.05,y],[x+w*.48,y-h*.35],[x+w*.5,y-h]];P(p,b,'#2a1813',1.6);clip(()=>path(p),()=>{R(x+w*.12,y-h,w*2,h*1.2,a);R(x-w*.28,y-h,w*.16,h*1.1,k);R(x-w*.02,y-h,w*.12,h*1.1,a);R(x-w,y-h,w*2,h*.32,'rgba(20,14,14,.45)')})}
const K_='#2a1912';
const D={
 pohon(x,y,h=52,w=34){bayang(x,y-1,w*.4);batang(x,y,w*.15,h*.36);rimbun(x,y-h*.63,w/2-2.2,h*.345,x+y)},
 pohonB(x,y,h=90,w=74){bayang(x,y-4,w*.6,14,.5);batang(x,y,w*.12,h*.5,'#4c3323','#7a5436','#9c7247');const q=['#14452a','#1f6330','#307a35','#4b9540','#68ad4b'];for(const [a,b,r] of [[-.3,.6,.25],[.3,.6,.26],[-.02,.52,.3],[-.2,.76,.25],[.2,.75,.27],[0,.86,.24]])rimbun(x+a*w,y-b*h-4,r*w,r*w*.8,x+a*99,q)},
 perdu(x,y,w=18,h=15,p){bayang(x,y-1,w*.6,h*.28,.3);rimbun(x,y-h*.5,w/2,h*.5,x+y,p)},
 semak(x,y,w=15,h=18){R(x-w/2,y-2,w+2,3.5,'rgba(23,63,37,.35)');rimbun(x,y-h*.5,w/2,h*.5,x+y,undefined,undefined,1)},
 perduG(x,y,w=18,h=15){D.perdu(x,y,w,h,['#12402f','#1b563a','#2a6d45','#3f8650','#5c9f5a'])},
 cemara(x,y,h=74,w=40){const r=rng(x*31+y),H2=h*.85,top=y-h,n=7,q=r()<.35?['#144630','#1f5f3a','#2e7845','#469152','#69ad62']:['#12433c','#1c5a4a','#297059','#3c8a69','#5aa67e'],T=[];
  bayang(x,y-2,w*.46,w*.19,.42);batang(x,y,w*.11,h*.26,'#3e251d','#6b4230','#8a5a3d');
  for(let i=n-1;i>=0;i--){const t=(i+1)/n,yb=top+H2*(.17+.83*i/(n-1)),yt=top+H2*Math.max(0,(i-1.6)/n),hw=w*.5*t**.86*(.95+r()*.08),k=Math.max(2,Math.round(hw/3.1)),tepi=[];
   for(let j=0;j<=k*2;j++){const u=j/k-1;tepi.push([x+u*hw*(j%2?.92:1+r()*.07),yb+(1-u*u)*h*.04-(j%2?h*.042:0)+(r()-.5)*2])}
   T.push([[[x-1,yt],...tepi,[x+1,yt]],yt,yb,hw,tepi])}
  for(const t of T)P(t[0],null,'#10302c',1.8);
  for(const [p,yt,yb,hw,tepi] of T){P(p,q[1]);const hh=yb-yt;clip(()=>path(p),()=>{R(x-hw,yb-hh*.1,hw*2,hh*.4,q[0]);
    for(let i=0;i<hw*7.5;i++){const u=r()*2-1,v=.15+r()*.85,X=x+u*hw*v,Y=yt+hh*v-r()*hh*.1,lit=.56-u*.42-(v>.9?.35:0)-(v<.45?.25:0)+(r()-.5)*.75;Ln([[X,Y],[X+u*2.6,Y+2+r()*2.4]],q[Math.max(0,Math.min(4,Math.round(lit*3.4+.5)))],1)}});c.globalAlpha=.6;Ln(tepi,'#123a35',.8);c.globalAlpha=1}},
 /* pagar tanaman: daftar kotak [x,y,w,h], bagian depan setinggi f */
 pagar(x,y,kotak,f=8){const r=rng(x*13+y*3);for(const [a,b,w,h] of kotak)R(a-1,b+h-2,w+3,4,'rgba(23,63,37,.3)');
  for(const [a,b,w,h] of kotak)RR(a-.8,b-.8,w+1.6,h+1.6,4,'#143d1f');
  for(const [a,b,w,h] of kotak)clip(()=>RR(a,b,w,h,3,'#1f5e2a'),()=>bintik(a,b+h-f,w,f,w*f/2.6,['#17502a','#256b2d','#2f7a30','#1b5628'],r));
  for(const [a,b,w,h] of kotak)clip(()=>RR(a,b,w,h-f+1.5,3,'#468f36'),()=>bintik(a,b,w,h-f+1,w*(h-f)/2.3,['#357f31','#4c9c3a','#5cab42','#6fba4a','#3a8733'],r,1.5,1));
  for(const [a,b,w,h] of kotak)for(let i=0;i<w/2;i++){const X=a+r()*(w-2),Y=b+h-f+(r()-.3)*2;if(!kotak.some(k=>k[1]!=b&&X>=k[0]&&X<k[0]+k[2]&&Y<k[1]+k[3]-f))R(X,Y,1.6,1.2,'#4f9f3c')}},
 bunga(x,y,w,h,cols=['#ffffff','#f3f5e6','#ffe98a']){const r=rng(x+y*5);rimbun(x,y-h/2,w/2,h/2,x+y,['#1d5a2a','#2a6f30','#398436','#4c973c','#5fa844']);for(let i=0;i<w*h/27;i++){const a=x+(r()-.5)*w*.86,b=y-h/2+(r()-.5)*h*.8,k=pick(r,cols);R(a-1,b,3,1,k);R(a,b-1,1,3,k);R(a,b,1,1,'#f2c14a')}},
 lampu(x,y,h=47){const k='#151d27';bayang(x,y-1,6,2.4,.35);B(x-2.5,y-6,5,6,'#34424f',k);B(x-1,y-h+16,2,h-21,'#40525f',k,.8);R(x-1,y-h+16,.8,h-21,'#71838d');P([[x-4,y-h+6],[x+4,y-h+6],[x+2.5,y-h+16],[x-2.5,y-h+16]],'#f1efdf',k,1.2);R(x,y-h+7,2.4,8,'#c8ccc4');P([[x-5,y-h+6],[x,y-h+1],[x+5,y-h+6]],'#33505a',k,1);R(x-.7,y-h-1,1.4,3,k)},
 bangku(x,y,w=28,k=['#b77a3d','#8d5527','#d29a57'],f='#5b5f66'){const h=20;R(x-w/2,y-2,w+2,3,'rgba(40,40,35,.3)');B(x-w/2,y-h,w,15,k[1],'#33231b');for(let i=0;i<4;i++){R(x-w/2,y-h+i*3.1,w,2.3,k[0]);R(x-w/2,y-h+i*3.1,w,.7,k[2])}R(x-w/2,y-h+12.6,w,2.4,k[1]);for(const s of [-1,1])B(x+s*(w/2+.5)-1,y-h-1,2,21,f,'#26252a',.7)},
 bangkuP(x,y){D.bangku(x,y,29,['#b7b6ae','#83847f','#d6d5cc'],'#8d8e8b')},
 bangkuS(x,y,s=1){R(x-7,y-3,16,4,'rgba(20,50,25,.35)');B(x-6,y-31,12,27,'#b5702f','#3a241a');for(let i=0;i<4;i++)R(x-6+i*3,y-31,2.2,27,i%2?'#c98743':'#bb7735');B(x+(s>0?-7.5:5.5),y-33,2,32,'#6a4a35','#2c1d17',.7);R(x-6,y-4,12,2.5,'#6f4526');R(x-5,y-2,1.6,3,'#2c1d17');R(x+4,y-2,1.6,3,'#2c1d17')},
 /* bangku miring: t=1 naik ke kanan, t=-1 turun ke kanan; sandaran di atas */
 bangkuM(x,y,t=1){const a=[x-10,y-11+t*5],b=[x+10,y-11-t*5],g=d=>[[a[0],a[1]+d],[b[0],b[1]+d]],k='#33231b';c.save();c.globalAlpha=.3;P([[a[0],a[1]+11],[b[0],b[1]+11],[b[0]+3,b[1]+14],[a[0]+3,a[1]+14]],'#173f25');c.restore();for(const q of [a,b])Ln([[q[0],q[1]],[q[0],q[1]+11]],k,2);P([...g(-5),...g(3).reverse()],'#a8693a',k,1.5);Ln(g(-3.4),'#d8a163',1);Ln(g(-.6),'#7c4a27',.9);P([a[0],b[0]].map((q,i)=>[q-1,[a,b][i][1]+3]).concat([[b[0]+2,b[1]+9],[a[0]+2,a[1]+9]]),'#c58748',k,1.4);Ln(g(6).map(q=>[q[0]+1,q[1]]),'#8a5429',.9)},
 patung(x,y){const k='#33363b';bayang(x,y,11,4);B(x-8,y-8,16,8,'#a5a69f',k);R(x-8,y-8,16,2,'#c9c9c0');B(x-5.5,y-15,11,7,'#8d8f8b',k);const p=[[x-5,y-15],[x-7,y-25],[x-5,y-33],[x-2,y-36],[x-2.5,y-41],[x,y-44],[x+2.5,y-41],[x+2,y-36],[x+6,y-32],[x+7,y-24],[x+5,y-15]];P(p,'#8a8e91','#2c3036',1.5);clip(()=>path(p),()=>{R(x-8,y-44,6,30,'#b3b6b4');R(x+4,y-34,5,20,'#63686d');Ln([[x-5,y-30],[x+4,y-24],[x-3,y-18]],'#595e63',1.4);Ln([[x+3,y-34],[x-1,y-27]],'#d4d5cf',1)})},
 tugu(x,y){const k='#3b3d40';bayang(x,y,9,3);B(x-6.5,y-8,13,8,'#a9aaa2',k);R(x-6.5,y-8,13,3,'#c7c7bd');E(x,y-10,5,4.5,'#8e918d',k,1);E(x,y-10.5,2.6,2.2,'#c5c8c0')},
 air(x,y){const k='#33363b',o=(a,b,d=0)=>[...Array(8)].map((_,i)=>{const t=(i+.5)/8*6.283;return [x+Math.cos(t)*a*1.04,y+d+Math.sin(t)*b*1.06]}),r=rng(x);E(x+2,y+6,30,21,'rgba(50,48,42,.28)');P(o(28,20,6),'#77766f',k,1.6);P(o(28,20),'#c3c1b6',k,1.4);P(o(24,16.4,.5),'#8f9089','#4a5560',1);
  const w=o(22.5,15,1.4);P(w,'#2f7fb0');clip(()=>path(w),()=>bintik(x-23,y-14,46,32,130,['#3f95c4','#57add6','#2a73a3','#86cbe6'],r,3,.9));
  B(x-4,y-5,8,10,'#9a9b95',k);E(x,y-7,11,4.6,'#b7b7ad',k,1.2);E(x,y-8,9,3.2,'#63b4dc');R(x-1.5,y-18,3,11,'#a9acab');
  E(x,y-16,11,13,'rgba(120,200,235,.35)');c.save();c.globalAlpha=.85;for(const s of [-1,1])for(const [a,h,q] of [[12,18,'#8fd3f0'],[10,20,'#bfe9fa'],[7,22,'#e9fbff'],[4,20,'#bfe9fa'],[13,13,'#6fc3ea']]){c.beginPath();c.moveTo(x,y-16);c.bezierCurveTo(x+s*a*.4,y-16-h*.75,x+s*a,y-14-h*.3,x+s*a*1.04,y-2);c.strokeStyle=q;c.lineWidth=1.9;c.stroke()}c.restore();for(let i=0;i<26;i++)R(x+(r()-.5)*26,y-30+r()*36,1.2,1.4,'#e6f9ff')},
 sepeda(x,y,k='#c23b36'){const h='#23242c';for(const a of [-8,7]){E(x+a,y-5,5,5,null,h,1.7);E(x+a,y-5,3.4,3.4,null,'#8b8f99',.6);R(x+a-.6,y-5.6,1.2,1.2,'#ddd')}Ln([[x-8,y-5],[x-3,y-11],[x+4,y-11],[x-1,y-5],[x-8,y-5]],k,1.5);Ln([[x+7,y-5],[x+3,y-13],[x+6,y-14]],k,1.5);Ln([[x-4,y-13],[x-1,y-13]],h,1.8)},
 sepedaD(x,y){const h='#23242c';E(x,y-5,2,5,null,h,1.6);Ln([[x-3.5,y-14],[x+3.5,y-13]],h,1.5);Ln([[x,y-14],[x,y-6]],'#6b5b8a',2)},
 surya(x,y){Ln([[x-2,y-9],[x-2,y]],'#4a4e57',3);const p=[[x-11,y-30],[x+12,y-18],[x+12,y+1],[x-11,y-11]];P(p.map(a=>[a[0]+1,a[1]+2]),'#3d424d');P(p,'#2d5da0','#d7dbe0',1.6);for(let i=1;i<5;i++)Ln([[x-11+i*4.6,y-30+i*2.4],[x-11+i*4.6,y-11+i*2.4]],'#88acd9',.6);for(let i=1;i<4;i++)Ln([[x-11,y-30+i*4.8],[x+12,y-18+i*4.8]],'#88acd9',.6)},
 kotakB(x,y){B(x-11,y-9,22,9,'#b1b0a5','#3b3d40');for(let i=0;i<3;i++)R(x-11,y-7+i*3,22,.7,'#7c7c74');D.bunga(x,y-8,22,10)},
 bak(x,y,w=41){B(x-w/2,y-12,w,12,'#cfcbc0','#4a4a48');R(x-w/2,y-4,w,4,'#9f9c92');R(x-w/2+2,y-11,w-4,5,'#6a4128');for(let i=0;i<4;i++)rimbun(x-w/2+5+i*(w-10)/3,y-15,7.4,6.4,x+i*9,['#17502a','#236b2d','#3a8c36','#5cab42','#7cc152'])},
 /* tanaman pot: j a=tegak, b=menyebar */
 pot(x,y,j='b',k='#d9d7d0'){const r=rng(x*3+y);E(x+1,y,7,2.4,'rgba(40,40,45,.28)');P([[x-5.5,y-8],[x+5.5,y-8],[x+4,y],[x-4,y]],k,'#3c3b42',1.2);R(x+1.5,y-7,3,6.5,mix(k,'#55506a',.35));E(x,y-8,5,1.6,'#5a3826');
  if(j=='a')return rimbun(x,y-17,5.6,9.4,x+y);Ln([[x,y-8],[x,y-16]],'#4a3324',1.4);
  for(let i=0;i<19;i++){const a=-Math.PI/2+(i/18-.5)*4.1+(r()-.5)*.25,l=6+r()*5,b=y-15,u=Math.cos(a),v=Math.sin(a);P([[x+u*2,b+v*2],[x+u*l*.6-v*2.3,b+v*l*.6+u*2.3],[x+u*l,b+v*l],[x+u*l*.6+v*2.3,b+v*l*.6-u*2.3]],pick(r,['#1b5b2d','#2b7a35','#42963f','#63b04c']),'#123d20',.6)}},
 /* ---------- kemah ---------- */
 tenda(x,y,s=1,k=['#a83a3a','#bf5650','#822c31','#dc8476']){const q=(a,b)=>[x+a*s,y+b],h='#22171c';c.save();c.globalAlpha=.35;P([q(-27,-13),q(0,4),q(31,-11),q(20,-18)],'#12361f');c.restore();const A=q(-10,-42),F=q(9,-34),L=q(-27,-16),G=q(-1,0),Z=q(28,-14);P([A,F,G,L],k[0],h,1.6);clip(()=>path([A,F,G,L]),()=>{P([A,F,q(3,-21),q(-8,-25),q(-16,-30)],k[1]);P([L,G,q(0,-4),q(-25,-20)],k[2]);Ln([q(-12,-40),q(-5,-30),q(4,-28)],k[3],1)});
  P([F,G,Z],k[1],h,1.6);P([q(10,-28),q(6,-4),q(19,-10)],'#241f2a');P([q(10,-30),q(6,-4),q(3,-2)],k[2]);P([F,q(19,-10),Z],k[0],h,.8);Ln([F,G],k[3],1);Ln([A,F],k[3],1);Ln([L,q(-30,-14)],h,1.4);Ln([Z,q(31,-12)],h,1.4)},
 api(x,y){{const g=c.createRadialGradient(x,y-6,2,x,y-6,44);g.addColorStop(0,'rgba(255,190,90,.42)');g.addColorStop(1,'rgba(255,180,80,0)');R(x-44,y-50,88,88,g)}E(x,y+1,18,10.5,'#2d2522');const bt=i=>{const a=i/14*6.283,X=x+Math.cos(a)*15,Y=y+Math.sin(a)*8.6;E(X,Y+.8,3.4,3,'#33333a');E(X,Y,2.9,2.4,i%2?'#a9aaa8':'#8f9194');E(X-.6,Y-.8,1.5,1,'#d7d6cf')};for(let i=7;i<15;i++)bt(i);for(const [a,b] of [[-10,3],[10,3],[-9,-3],[9,-3],[0,5]]){Ln([[x+a,y+b],[x,y-4]],'#1d1311',4.4);Ln([[x+a,y+b],[x,y-4]],'#6a3a22',2.6)}for(let i=0;i<8;i++)bt(i);if(diam)D.nyala(x,y)},
 nyala(x,y){const f=(w,h,k,o=0)=>{c.beginPath();c.moveTo(x-w,y-5);c.bezierCurveTo(x-w*1.3,y-5-h*.45,x-w*.3,y-5-h*.5,x-w*.35+o,y-5-h*.8);c.bezierCurveTo(x,y-5-h*.6,x+w*.1,y-5-h*.8,x+o,y-6-h);c.bezierCurveTo(x+w*.5,y-5-h*.7,x+w*.5,y-5-h*.5,x+w*.7,y-5-h*.62);c.bezierCurveTo(x+w*1.1,y-5-h*.3,x+w*1.2,y-4,x,y-2);c.closePath();c.fillStyle=k;c.fill()};f(9,23,'#e4571f');f(7.6,19,'#f98a22',.6);f(5.6,14,'#ffc13b');f(3.4,9,'#fff3a6');R(x-7,y-28,1.4,1.6,'#ffb13b');R(x+6,y-25,1.2,1.4,'#ff8a2b')},
 /* batang rebah: g sudut derajat, p panjang, t tebal */
 kayu(x,y,g=0,p=28,t=10){const r=rng(x+y);c.save();c.translate(x,y+3);c.rotate(g/57.3);R(-p/2,-t/2,p+2,t+1,'rgba(50,36,20,.3)');c.restore();c.save();c.translate(x,y);c.rotate(g/57.3);if(Math.abs(g)>90)c.scale(1,-1);clip(()=>RR(-p/2,-t/2,p,t,4,'#7a5232',K_,2.4),()=>{R(-p/2,-t/2,p,2.8,'#9c6f45');R(-p/2,t/2-3,p,3,'#573821');for(let i=0;i<9;i++)R(-p/2+r()*p*.8,-t/2+2+r()*(t-4),3+r()*6,.8,pick(r,['#57351f','#8c5a33','#452918']))});RR(-p/2,-t/2,p,t,4,null,K_,1.1);if(g){E(p/2-2,0,3.4,t/2-.3,'#c99c63',K_,1.2);E(p/2-2,0,1.8,t/4,null,'#946a3e',.8)}else for(const s of [p/2-3.4,-p/2+.6])R(s,-t/2+1.2,2.8,t-2.4,'#b98b55');c.restore()},
 tunggul(x,y,w=13,akar=0){E(x+1,y-1,w*.6,w*.28,'rgba(50,36,20,.35)');if(akar)P([[x-w*.5,y-5],[x-w*.8,y+1],[x-w*.2,y-1],[x,y+2],[x+w*.3,y-1],[x+w*.8,y+1],[x+w*.5,y-5]],'#6b4226',K_,1.4);RR(x-w/2,y-11,w,11,3,'#6b4226',K_,1.5);for(let i=0;i<4;i++)R(x-w/2+1.5+i*3,y-7,1,6,i%2?'#4d2e1c':'#8b5a35');E(x,y-11,w/2,3.5,'#d0a46c',K_,1.2);E(x,y-11,w/4,1.6,null,'#a0723f',.8)},
 tumpuk(x,y,s=1){for(const [a,b] of [[-2,-12],[-5,-6],[2,-7],[-9,0],[-2,-1],[5,-2]].reverse()){const l=d=>[[x+a*s,y+b*s-3+d],[x+(a+10)*s,y+(b-8)*s-3+d]];Ln(l(0),K_,7*s);Ln(l(0),'#7a4b2c',5*s);Ln(l(-1.5*s),'#9f6b3f',1);E(x+a*s,y+b*s-3,2.8*s,2.8*s,'#cfa26b',K_,1)}},
 ransel(x,y,k='#3f659f'){const d=mix(k,'#14141f',.45),h='#1b1a22';R(x-7,y-2,15,3,'rgba(20,40,25,.35)');RR(x-6.5,y-16,13,16,4,k,h,1.5);R(x-5,y-15,9,2,mix(k,'#ffffff',.25));B(x-4,y-7,8,5.5,d,h,.7);R(x-4,y-11,1.4,4,d);R(x+3,y-11,1.4,4,d)},
 warung(x,y,s=1){const q=(a,b)=>[x+a*s,y+b],K='#24160f';c.save();c.globalAlpha=polos?0:.38;P([q(-30,-8),q(-6,5),q(32,-12),q(20,-26)],'#12301f');c.restore();
  P([q(-25,-46),q(26,-58),q(26,-24),q(-8,-12),q(-25,-22)],'#2a1d1c');for(const [a,b,d] of [[-25,-46,-23],[22,-58,-26]])P([q(a,b),q(a+3,b),q(a+3,d),q(a,d)],'#6b4026',K,1);
  for(const [a,b,k] of [[-2,-32,'#e8e6d8'],[4,-34,'#d4e6ee'],[12,-35,'#f0ead2'],[18,-37,'#cfdfe6']])B(x+a*s-1.5,y+b,3,4,k,'#4c4a50',.5);
  P([q(-25,-27),q(-9,-19),q(-9,-1),q(-25,-10)],'#5d3621',K,1.4);P([q(-9,-19),q(29,-31),q(27,-14),q(-9,-1)],'#80502f',K,1.4);for(let i=1;i<8;i++)Ln([q(-9+i*4.6,-18-i*1.45),q(-9+i*4.5,-2-i*1.55)],'#5a351f',1);for(let i=1;i<4;i++)Ln([q(-25+i*4,-26+i*2),q(-25+i*4,-10+i*2.2)],'#41251a',.9);
  P([q(-27,-28),q(12,-40),q(31,-32),q(-9,-19.5)],'#a56e3f',K,1.3);P([q(-9,-19.5),q(31,-32),q(31,-29.5),q(-9,-17)],'#c48b54');
  for(const [a,b,k] of [[-1,-24,'#dfeaf0'],[4,-26,'#bcd5e4'],[19,-30,'#e6eef0'],[14,-29,'#93bcd6']])E(x+a*s,y+b,2.2,2.8,k,'#3b3a46',.8);
  P([q(-8,-46),q(-5,-46),q(-5,-19),q(-8,-18)],'#7a4a2c',K,1);P([q(26,-55),q(29,-55),q(29,-31),q(26,-30)],'#7a4a2c',K,1);
  const r=[q(-31,-51),q(14,-69),q(31,-53),q(-12,-36)];P(r,'#8a5836',K,1.7);clip(()=>path(r),()=>{for(let i=0;i<11;i++){const a=i/10;Ln([q(-31+45*a,-51-18*a),q(-12+43*a,-36-17*a)],'#6a4027',1.1);Ln([q(-29.6+45*a,-51.4-18*a),q(-10.6+43*a,-36.4-17*a)],'#a9724a',.9)}});Ln([q(-12,-35),q(31,-52)],'#4b2b1b',2.2);
  ['#f3ecd2','#f0d9a6','#e7e9df','#f3ecd2'].forEach((k,i)=>{const a=.2+i*.2;B(x+(-12+43*a)*s-1.6,y-34-17*a,3.6,4,k,'#5a4030',.5)})},
 peti(x,y){const K='#24160f';P([[x-9,y-12],[x,y-16],[x+9,y-12],[x+9,y-3],[x,y+1],[x-9,y-3]],'#7b4c2d',K,1.4);P([[x-9,y-12],[x,y-16],[x+9,y-12],[x,y-8]],'#a06a3e',K,1);Ln([[x,y-8],[x,y]],K,1);Ln([[x-9,y-7.5],[x,y-3.5],[x+9,y-7.5]],'#4c2d1c',1)},
 tiang(x,y,h=46){if(!polos)R(x-3,y-2,8,3,'rgba(20,40,25,.35)');B(x-2,y-h,4,h,'#6e4429','#24160f',1);R(x-1.6,y-h,1.2,h,'#9a6740');R(x-2,y-h,4,2.4,'#b58355')},
 kabel(x,y,x2,y2,n=4){const at=lengkung(x,y,x2,y2);Ln([...Array(13)].map((_,i)=>at(i/12)),'#2a2320',.9);for(let i=1;i<=n;i++){const [X,Y]=at(i/(n+1));c.save();const g=c.createRadialGradient(X,Y+2,.5,X,Y+2,7);g.addColorStop(0,'rgba(255,236,170,.75)');g.addColorStop(1,'rgba(255,225,140,0)');R(X-7,Y-5,14,14,g);c.restore();E(X,Y+2,1.7,1.9,'#fffbe0')}},
 meja(x,y,s=1){const q=(a,b)=>[x+a*s,y+b],pl=(p,n=4)=>{P(p,'#b07a47',K_,1.5);for(let i=1;i<n;i++){const t=i/n,l=(a,b)=>[a[0]+(b[0]-a[0])*t,a[1]+(b[1]-a[1])*t];Ln([l(p[0],p[3]),l(p[1],p[2])],'#7a4e2b',.9)}Ln([p[3],p[2]],'#6a4126',2)};c.save();c.globalAlpha=.35;P([q(-24,-12),q(-2,6),q(26,-12),q(10,-24)],'#12301f');c.restore();for(const [a,b] of [[-14,-8],[16,-16],[0,-2],[-18,-6]])Ln([q(a,b-8),q(a,b)],K_,2.4);pl([q(-25,-17),q(0,-31),q(4,-28),q(-21,-14)],2);pl([q(-18,-20),q(10,-37),q(23,-30),q(-4,-13)]);pl([q(-5,-5),q(21,-20),q(26,-17),q(0,-1)],2);Ln([q(1,0),q(1,4)],K_,2);Ln([q(24,-16),q(24,-11)],K_,2)},
 bekal(x,y){y-=26;E(x-5,y,4,2,'#d9523f','#5a2420',.8);E(x+5,y-5,3.6,3.4,'#b86a4a','#43231a',.9);R(x+2,y-9,6,1.6,'#6d3a2a');E(x-1,y-5,2.4,1.6,'#f0ece0','#5a564e',.7)},
 kursi(x,y){R(x-15,y-3,32,5,'rgba(18,48,31,.4)');for(const a of [-13,12])B(x+a-1,y-20,2,20,'#6b4227',K_,.7);B(x-14,y-23,28,9,'#8a5632',K_);R(x-14,y-20,28,.9,'#57331e');R(x-14,y-17,28,.9,'#57331e');R(x-14,y-23,28,1,'#b67c4c');B(x-16,y-11,32,5,'#a66b3d',K_);R(x-16,y-11,32,1.2,'#cb9058')},
 kursiM(x,y,s=1){const q=(a,b)=>[x+a*s,y+b];c.save();c.globalAlpha=.35;P([q(-18,0),q(16,-12),q(20,-6),q(-10,5)],'#12301f');c.restore();P([q(-17,-20),q(10,-29),q(12,-18),q(-16,-8)],'#8a5632',K_,1.5);for(const t of [4,8])Ln([q(-17,-20+t),q(11,-29+t)],'#5a351f',1);P([q(-16,-9),q(12,-18),q(17,-14),q(-11,-4)],'#a66b3d',K_,1.5);for(const [a,b] of [[-15,0],[-10,3],[16,-6],[11,-9]])Ln([q(a,b-7),q(a,b)],K_,1.7)},
 papan(x,y){P([[x-7,y-19],[x+6,y-20],[x+8,y],[x-9,y-1]],'#6b4227','#24160f',1.3);P([[x-5,y-17],[x+4.5,y-18],[x+6,y-4],[x-6.5,y-5]],'#26343a');for(let i=0;i<3;i++)Ln([[x-4,y-14+i*3.4],[x+2+i,y-14.5+i*3.4]],'#b9d0cf',.8)},
 batu(x,y,w=12){E(x+1,y+1,w*.6,w*.25,'rgba(20,45,40,.3)');const p=[[x-w*.5,y-1],[x-w*.42,y-w*.4],[x-w*.1,y-w*.6],[x+w*.3,y-w*.52],[x+w*.5,y-w*.2],[x+w*.42,y]];P(p,'#8e8f86','#3d4145',1.2);clip(()=>path(p),()=>{P([[x-w*.45,y-w*.35],[x-w*.1,y-w*.6],[x+w*.28,y-w*.5],[x,y-w*.3]],'#bcbab0');R(x+w*.1,y-w*.25,w*.5,w*.4,'#6b6e6c')})},
 ranting(x,y){for(const a of [-7,-4,0,4,7]){Ln([[x+a,y],[x+a*.1,y-17]],'#24160f',2.6);Ln([[x+a,y],[x+a*.1,y-17]],'#8a5d3b',1.2)}},
 silang(x,y){for(const p of [[-12,-2,10,-12],[-10,-13,11,-2],[-12,-7,8,-4]]){const l=d=>[[x+p[0],y+p[1]+d],[x+p[2],y+p[3]+d]];Ln(l(0),'#24160f',5);Ln(l(0),'#7a4b2c',3);Ln(l(-.8),'#a5703f',.8)}},
 /* batang besar di bawah tajuk hutan; j=1 lebih jauh dan gelap */
 hutan(x,y,h=52,w=20,j=0){const a=j?['#3b3b2c','#262f2a','#4b4733','#141f22']:['#6a5636','#42382a','#8d7546','#1d1a18'],r=rng(x);c.save();c.globalAlpha=.45;E(x,y,w*1.3,6,'#0f2c28');c.restore();const p=[[-1.1,-h-9],[-.36,-h*.62],[-.4,-h*.25],[-1.05,-1],[-.5,-2],[-.25,4],[.1,-1],[.45,3],[.55,-2],[1.1,-1],[.45,-h*.25],[.4,-h*.62],[1.1,-h-10],[.6,-h-12],[0,-h*.78],[-.5,-h-12]].map(q=>[x+q[0]*w,y+q[1]]);P(p,a[0],a[3],1.7);
  clip(()=>path(p),()=>{P([[x+w*.12,y-h-14],[x+w*1.2,y-h-14],[x+w*1.2,y+5],[x+w*.2,y+5]],a[1]);for(let i=0;i<30;i++){const X=x+(r()-.5)*w*1.1,Y=y-h+r()*h;Ln([[X,Y],[X+(X-x)*.06,Y+5+r()*9]],pick(r,[a[1],a[2],a[2],a[3]]),.9)}const g=c.createLinearGradient(0,y-h-12,0,y-h*.35);g.addColorStop(0,'rgba(8,26,26,.92)');g.addColorStop(1,'rgba(8,26,26,0)');R(x-w*2,y-h-14,w*4,h,g)})},
};
/* ---------- gedung ---------- */
const TB='#8d96a6',TG='#343c4d',GL='#1f2636';
function kaca(x,y,w,h,n,hijau=0){const r=rng(x*3+y),q=w/n,g=c.createLinearGradient(0,y,0,y+h);(hijau?['#8fb9ae','#a9cfc6']:['#86aebd','#b3d3dc']).forEach((k,i)=>g.addColorStop(i,k));B(x,y,w,h,'#51708a',TG);for(let i=0;i<n;i++){const a=x+i*q+.8,b=q-1.6;R(a,y+1.4,b,h-2.8,g);clip(()=>{c.beginPath();c.rect(a,y+1.4,b,h-2.8)},()=>{const o=r()*h*.5;c.globalAlpha=.5;Ln([[a-2,y+h*.55+o],[a+b+2,y+h*.15+o]],'#e6f5f5',2.4);Ln([[a-2,y+h*.75+o],[a+b+2,y+h*.35+o]],'#e6f5f5',.9);c.globalAlpha=1});R(a+b,y,.9,h,'#33475c')}R(x,y,w,1.4,'#b9c6d1')}
function lantai(x,y,w,h,s=12.9){const r=rng(x+y);clip(()=>{c.beginPath();c.rect(x,y,w,h)},()=>{for(let b=y;b<y+h;b+=s)for(let a=x;a<x+w;a+=s)R(a,b,s,s,pick(r,['#ebe9e0','#e4e2d9','#efede5','#e7e5dc']));for(let i=0;i<w*h/150;i++){const a=x+r()*w,b=y+r()*h;Ln([[a,b],[a+4+r()*6,b-2-r()*4],[a+9+r()*9,b-6-r()*6]],pick(r,['#cbc7ba','#f2f0e8','#d2cdbf']),.7)}for(let a=x;a<x+w;a+=s)R(a,y,.8,h,'#b5b3aa');for(let b=y;b<y+h;b+=s)R(x,b,w,.8,'#b5b3aa');const g=c.createLinearGradient(0,y,0,y+9);g.addColorStop(0,'rgba(60,65,85,.4)');g.addColorStop(1,'rgba(60,65,85,0)');R(x,y,w,9,g)})}
function tembok(x,y,w,h){B(x,y,w,h,TB,TG);R(x,y,w,1,'#bcc3ce')}
const lubang=(x,y,w,h)=>{B(x-2,y-2,w+4,h+4,TB,TG);B(x,y,w,h,GL,TG)};
function permadani(x,y,w,h){B(x,y,w,h,'#8d8876','#6d6959',.8);R(x+4,y+4,w-8,h-8,'#e8e5da');const X=x+w/2,Y=y+h/2,p=w/2-4,q=h/2-4;clip(()=>{c.beginPath();c.rect(x+4,y+4,w-8,h-8)},()=>{for(const [a,k] of [[1.5,'#9a9583'],[1.2,'#e8e5da'],[.98,'#8d8876'],[.74,'#e8e5da'],[.52,'#8d8876'],[.34,'#e8e5da'],[.2,'#8d8876']])P([[X-p*a,Y],[X,Y-q*a],[X+p*a,Y],[X,Y+q*a]],k)})}
const kursiK=(x,y)=>{E(x,y+1,6,2,'rgba(40,45,60,.3)');RR(x-5,y-10,10,9,3,'#3b4353','#171b25',1.2);R(x-3.5,y-9,7,1.4,'#6a7486');R(x-6,y-2,12,2.6,'#262c39')};
function gedung(){const r=rng(9),sofa=(x,y,h)=>{B(x,y,10,h,'#85827b',TG);B(x+2,y+2,7,h-4,'#aba79e','#6b6862',.6)};R(92,279,492,6,'rgba(50,50,50,.25)');
  R(91,69,150,213,TG);R(92.2,70.2,147.6,210.6,TB);R(435,69,150,213,TG);R(436.2,70.2,147.6,210.6,TB);R(239,90,198,188,TG);R(239,91,198,186,TB);
  // aula tengah
  lantai(241,124,194,120);kaca(241,94,194,30,15,1);clip(()=>{c.beginPath();c.rect(320,96,36,27)},()=>{R(319,95,40,30,'#8f9690');for(let k=0,y=96;y<124;y+=5.2,k++)for(let x=312+(k%2)*6;x<360;x+=12)R(x,y,11.3,4.5,pick(r,['#aeb3ad','#b6bab3','#a6aca7']))});for(const x of [320,338,356])R(x-.7,95,1.6,28,'#33475c');permadani(305,174,65,46);
  // sayap kiri
  lantai(98,102,117,48);kaca(98,74,130,27,10,1);for(let i=0;i<12;i++)R(111+(r()*7|0)*12.9,115+(r()*3|0)*12.9,12,12,pick(r,['rgba(120,125,130,.35)','rgba(90,98,104,.3)']));
  for(const y of [95,108,121]){B(100,y,9,8,'#6f7887',TG);R(101,y+1,7,2.4,'#aab4bf')}
  B(146,100,30,18,'#272d3a',TG);for(let i=0;i<7;i++)R(148+i*4,102,1.8,15,'#8c95a5');Ln([[146,86],[146,100]],'#272d3a',1.6);B(214,94,11,21,'#4f6f93',TG);for(let i=0;i<4;i++)R(215,96+i*5,9,1.4,'#9dbbd4');B(202,133,10,15,'#3f4c63',TG);R(203,135,8,2,'#7d8ca5');R(203,140,8,2,'#7d8ca5');
  E(181,125,5.4,5,'#5b6478',TG,1);E(156,137,6.6,5.4,'#8a93a6','#656d7e',1);B(190,107,9,11,'#6d7787',TG);R(190,113,9,4,'#4d8b45');
  tembok(93,150,122,4);lantai(98,180,141,67);kaca(98,155,52,24,4);kaca(176,155,37,24,3);B(150,155,26,24,'#c3c9ca',TG,.8);R(162.6,155,1,24,TG);
  lubang(97,135,12,13);lubang(230,74,7,42);lubang(218,118,19,14);lubang(218,136,19,28);R(230,112,7,8,GL);permadani(137,197,51,44);
  B(214,168,24,28,'#c5c1b8',TG);R(214,190,24,6,'#8b8880');B(221,172,6,16,'#31485a',TG);R(222,174,4,8,'#8fd0c5');lubang(230,229,8,17);sofa(100,196,22);sofa(100,221,25);B(113,241,10,5,'#4b5567',TG);
  // sayap kanan
  kaca(449,74,51,27,4,1);R(500,74,80,28,'#cbc8be');R(500,74,80,2,'#e5e2d8');for(const x of [527,540,554]){B(x,77,9.5,13,'#eef2f1',TG,.9);R(x+1.4,82,6.6,6.6,'#6fa3c6');R(x+1.4,86,6.6,2.6,'#3f78a3')}
  R(460,103,120,30,'#e4e2da');for(let j=0;j<5;j++)for(let i=0;i<19;i++)if((i+j)%2)R(460+i*6.3,103+j*6,6.3,6,'#8b8c88');R(449,102,12,15,'#d5d3ca');E(454,111,4,4,'#6f7887',TG,1);B(488,96,9,18,'#8a94a4',TG);R(490,98,5,4,'#2c394b');R(490,105,5,2,'#d9dee3');B(540,100,20,17,'#e9ecec',TG);R(541,101,18,8,'#cfe2e8');B(541,118,20,9,'#4b5567',TG);B(565,112,10,16,'#4f596b',TG);R(566,116,8,1.4,'#8b96a8');
  tembok(438,133,143,4);lantai(441,164,139,83);kaca(462,138,102,25,8);lubang(567,138,12,25);lubang(440,74,7,42);lubang(440,119,19,14);R(440,112,7,9,GL);lubang(440,136,19,28);permadani(487,197,50,44);
  B(438,168,23,28,'#c5c1b8',TG);R(438,190,23,6,'#8b8880');B(448,172,7,16,'#31485a',TG);E(451.5,180,2.6,5,'#6fbf52');lubang(440,229,7,17);B(463,158,7,10,'#5d6778',TG);B(463,172,7,18,'#d9d7cf',TG);R(464,180,5,6,'#7c8593');
  B(566,199,9,11,'#a8a59d',TG);E(570.5,214,4.6,4.4,'#dcdad2',TG,1);sofa(566,221,25);B(552,241,10,5,'#4b5567',TG);
  B(487,171,51,7,'#77756c',TG);B(487,163,51,9,'#eeece4',TG);for(const [x,y] of [[494,155],[520,154]]){B(x,y,9,7,'#39424f',TG,.8);R(x+3.5,y+7,2,3,'#222a36')}B(507,163,10,4,'#4c5565',TG,.6);
  // meja resepsionis
  P([[292,130],[383,130],[383,141],[373,151],[302,151],[292,141]],'#d6d4ca');for(const x of [311,337,363])kursiK(x,143);P([[292,141],[302,151],[373,151],[383,141],[383,149],[373,160],[302,160],[292,149]],'#77756c',TG,1.3);for(const x of [320,338,356])R(x,152,.8,8,'#55534c');P([[292,141],[302,151],[373,151],[383,141],[383,130],[378,130],[378,138],[370,145],[305,145],[297,138],[297,130],[292,130]],'#f0eee6',TG,1.3);E(301,141,2.8,3,'#54a046','#22502a',.8);
  // tembok depan, jendela, pintu
  tembok(92,247,148,4);tembok(436,247,148,4);tembok(240,243,196,4);R(93,251,146,30,'#4d5a70');R(437,251,146,30,'#4d5a70');
  for(const f of [x=>x,(x,w)=>M(x)-w]){kaca(f(98,39),252,39,26,3);kaca(f(139,9),249,9,30,1);kaca(f(179,9),249,9,30,1);kaca(f(192,39),252,39,26,3);const p=f(150,27);kaca(p,256,27,25,2);R(p+11.4,266,1.2,6,'#2c3546');R(p+14.4,266,1.2,6,'#2c3546');B(f(232,8),250,8,29,'#3b4357',TG)}
  kaca(241,248,78,28,6);kaca(357,248,78,28,6);kaca(320,251,36,26,2);R(335.4,261,1.2,7,'#2c3546');R(339.4,261,1.2,7,'#2c3546');
  for(const a of [[250,140],[426,140],[250,243,'b','#7a4a30'],[426,243,'b','#7a4a30'],[129,117],[107,194,'b','#b5653c'],[514,113,'b','#b98a70'],[569,197,'b','#b5653c'],[570,113],[299,133],[376,133]])D.pot(...a)}
/* ---------- jembatan batu, kayu, baja ---------- */
function jembatan(){const r=rng(8),K='#34363b';
  c.beginPath();c.moveTo(694,164);c.lineTo(824,164);c.lineTo(812,182);c.lineTo(803,186);c.quadraticCurveTo(796,166,760,166);c.quadraticCurveTo(722,166,715,186);c.lineTo(706,182);c.closePath();c.fillStyle='#75746d';c.fill();c.strokeStyle=K;c.lineWidth=1.6;c.stroke();clip(()=>{c.beginPath();c.rect(694,164,130,24)},()=>{for(let y=164,i=0;y<184;y+=4.6,i++)for(let x=690+(i%2)*4;x<826;x+=8)if(((x+4-760)/45)**2+((y+2-189)/24)**2>1)R(x,y,7,3.8,pick(r,['#85837b','#7b7971','#8e8c84']));for(const [q,w] of [['#34363b',7.6],['#9a978d',5.4]]){c.beginPath();c.ellipse(760,190,44,22.5,0,3.14,6.29);c.strokeStyle=q;c.lineWidth=w;c.stroke()}for(let i=1;i<18;i++){const t=3.14+i/18*3.14,u=Math.cos(t),v=Math.sin(t);Ln([[760+u*41,190+v*19.8],[760+u*47,190+v*25.2]],'#4b4b48',.9)}});
  R(686,116,144,32,'#85827a');for(let x=686,i=0;x<829;x+=7.2,i++)for(let y=108+(i%2)*4;y<148;y+=8){const a=Math.max(116,y);R(x,a,6.4,y+7.2-a,pick(r,['#aca89d','#b5b1a6','#a39f94','#bab6ac']))}R(686,116,144,3,'rgba(40,40,40,.35)');
  for(const [y,h] of [[103,14],[148,17]]){B(690,y,136,h,'#9a978e',K,1.3);R(690,y,136,h*.45,'#bab7ad');for(let x=700;x<826;x+=13)R(x,y,.9,h,'#6c6a64');R(690,y+h*.45,136,1,'#6c6a64');for(const x of [685,820]){B(x,y-3,11,h+7,'#a09d94',K,1.3);R(x,y-3,11,6,'#cac7bd');R(x,y+3,11,.9,'#6c6a64')}}
  const k='#2c1a12';B(686,316,140,42,'#8a5a30',k,1.4);for(let x=686;x<825;x+=5.8){R(x,316,5,42,pick(r,['#a56f3d','#98642f','#b07a45','#9c6938']));R(x,316,1,42,'#c08a53');R(x+5,316,.9,42,'#4c2f1b')}R(686,354,140,4,'#6a4226');
  for(const y of [306,346]){for(const [d,w,q] of [[4,4.4,k],[4,2.4,'#b07f49'],[10,3,k],[10,1.6,'#8c5c33']])Ln([[688,y+d],[824,y+d]],q,w);for(const x of [688,709,732,755,778,801,824]){const u=x==688||x==824,w=u?5:3.4;B(x-w/2,y-(u?6:2),w,u?24:17,'#9c6836',k,1);R(x-w/2,y-(u?6:2),1.3,u?24:17,'#cc9a5f')}}
  const j='#272f3d';c.beginPath();c.moveTo(686,553);c.lineTo(820,553);c.lineTo(820,574);c.lineTo(815,576);c.quadraticCurveTo(798,558,753,558);c.quadraticCurveTo(708,558,692,576);c.lineTo(686,574);c.closePath();c.fillStyle='#5f6979';c.fill();c.strokeStyle=j;c.lineWidth=1.5;c.stroke();for(const m of [1,-1])for(let i=0;i<5;i++)Ln([[753+m*(64-i*7),554],[753+m*(60-i*7),571-i*3.1]],j,1.2);
  B(670,506,168,33,'#a4a9ae',j,1.4);for(let x=670,i=0;x<837;x+=12.92,i++){R(x,506,12,33,i%2?'#a9aeb3':'#b1b6ba');R(x+12,506,.9,33,'#7a828d')}R(670,506,168,3,'rgba(30,36,50,.3)');R(670,536,168,3,'#7f8792');
  for(const [y,h] of [[492,11],[535,15]]){for(let x=679;x<832;x+=12.4)B(x,y+3,2,h-3,'#8e98a6',j,.7);B(676,y,158,2.6,'#b8c1cc',j,1);B(676,y+h-2,158,2.4,'#8e98a6',j,1);if(h>12){B(676,y+3,158,8,'#7e8897',j,.8);for(let x=681;x<830;x+=12.4)B(x,y+4.5,8.4,4.6,'#c2c9d0',j,.7)}for(const x of [674,831])B(x,y-2,5,h+5,'#a2acb8',j,1)}}
/* ---------- DAFTAR BENDA: [jenis, x, y alas, ...ukuran] ---------- */
const HIJAU=['#4f7d3f','#6c9a50','#365a30','#9cc07a'],ZAITUN=['#6d7d4c','#8b9a64','#4b5a37','#b5c08b'],BIRU=['#3a68a3','#5583bd','#294d7d','#8fb3d8'],ORANYE=['#e2654a','#d9503f','#f0a24a'];
const kembar=l=>l.flatMap(a=>[a,[a[0],M(a[1]),...a.slice(2)]]);
const BENDA=[
 // pepohonan taman
 ...[45,100,153,206,286,397,529,654].map(y=>['pohon',14,y]),['perdu',5,308,14,15],['perdu',24,308,16,16],['perdu',5,232,16,18],['perdu',22,232,18,18],
 ...[64,111,171,220,274,400,452,508,565,612].map(x=>['pohon',x,31,52,37]),['perdu',42,36],['perdu',88,27,14,14],['perdu',140,28,22,16],['perdu',196,27,15,14],['perdu',481,28,16,14],['perdu',534,28,15,14],['kotakB',246,37],['kotakB',428,37],
 ...[86,134,207,468,540,593].map(x=>['pohon',x,652,52,37]),['perdu',50,638,20,16],['perdu',170,638,21,16],['perdu',504,638,20,16],['perdu',624,638,18,16],
 ...[37,376,576,634].flatMap(y=>[['lampu',292,y],['lampu',382,y]]),
 ...[140,198,476,535].map(x=>['bangku',x,52]),...[79,91,103,566,576,586,597,608,619].map(x=>['sepedaD',x,52]),
 ['sepeda',26,435],['sepeda',26,456,'#50607f'],['sepeda',26,477],['surya',19,566],['surya',19,600],
 // sekeliling gedung
 ...kembar([[103,20],[125,16],[156,28],[176,16],[191,15],[209,18],[233,18],[256,22],[279,23]].map(([y,h])=>['semak',82,y,16,h]).concat([['bak',98,306],['bak',232,306],['pot',130,303,'a'],['pot',199,303,'a'],['pot',274,291,'a'],['pot',300,288,'a']])),
 // taman tengah, kiri dan kanan bercermin
 ...kembar([['pohon',101,396,55,34],['patung',251,412],['tugu',101,413],['pohon',254,478,54,32],['pohon',100,478,54,32],['bunga',138,389,24,14],['bunga',122,387,12,8,['#f0a24a','#f6c65b']],['bunga',212,391,24,16],['bunga',234,390,18,15,['#ffffff','#ffe98a','#f5a05a']],['bunga',142,481,13,6],['bunga',207,481,14,7],['bangkuS',291,411],['bangkuS',291,482],['bunga',292,495,11,9],
  ['perdu',84,577,21,20],['bunga',111,571,34,12,ORANYE],['bunga',139,575,24,16],['bunga',213,575,24,17],['bunga',240,571,38,12,ORANYE],['perdu',271,577,21,20],['bangkuP',113,593],['bangkuP',240,593],['air',176,426]]),
 ['bangkuM',128,409,1],['bangkuM',227,409,-1],['bangkuM',132,481,-1],['bangkuM',221,481,1],['bangkuM',449,409,1],['bangkuM',548,409,-1],['bangkuM',455,481,-1],['bangkuM',544,481,1],
 ...[[[73,356,78,18],[73,356,14,58]],[[201,356,80,18],[267,356,14,58]],[[73,443,14,55],[73,480,78,18]],[[201,480,80,18],[267,443,14,55]],[[74,540,77,18]],[[202,540,79,18]],[[240,74,58,16]],[[231,616,50,18],[231,616,14,40]]].flatMap(k=>[k,k.map(([x,y,w,h])=>[M(x)-w,y,w,h])]).map(k=>['pagar',k[0][0],Math.min(k[0][1],k[1]?.[1]??999)+18,k]),
 // tepi barat sungai
 ...[[43,64],[157,64],[250,56],[356,60],[547,66]].map(([y,h])=>['pagar',641,y+h-6,[[641,y,13,h]]]),
 ['pohon',669,290,54,37],['pohon',685,443,52,37],['pohon',660,487,54,37],['pohon',645,660,50,36],['perdu',668,185,24,24],['perdu',680,188,18,18],['perdu',666,306,15,15],['perdu',668,375,22,20],['perdu',663,570,16,16],['bunga',671,616,16,14],
 // tepi timur sungai
 ['cemara',855,105,75,42],['perduG',885,104,26,23],['perdu',842,189,17,18],['cemara',843,279,70,42],['cemara',868,301,74,42],['perduG',888,258,24,24],['pohon',880,217,62,44],['cemara',911,244,72,42],['perdu',825,484,16,18],['perdu',853,568,26,24],['perdu',869,580,20,20],['pohon',903,592,66,47],
 // hutan tengah
 ['cemara',1014,277,74,42],['cemara',1038,271,63,38],['cemara',1043,356,66,38],['cemara',1067,364,68,40],['pohon',930,387,62,40],['pohonB',967,389,74,50],['pohonB',1010,391,94,78],['perduG',1052,362,40,26],['perduG',985,312,34,24],['perduG',1064,250,40,40],
 ['cemara',877,417,72,42],['cemara',911,428,70,42],['cemara',938,466,72,42],['pohon',891,472,62,42],['cemara',858,490,72,42],['cemara',911,494,70,42],['perduG',946,492,18,16],['cemara',1090,438,72,42],['perdu',1120,399,19,18],
 ['cemara',1139,194,72,42],['cemara',1214,188,72,42],['cemara',1175,193,74,42],['cemara',1200,213,70,42],['perduG',1235,204,18,17],['cemara',1261,296,73,42],['cemara',1302,291,74,42],['cemara',1343,275,68,40],['cemara',1329,317,66,42],['cemara',1365,312,74,42],['perduG',1234,275,28,25],['perdu',1250,314,28,24],['perdu',1285,320,28,24],
 ['cemara',1233,402,68,42],['cemara',1261,417,76,42],['cemara',1202,432,72,42],['pohon',1233,446,66,46],['cemara',1159,525,73,44],['cemara',961,611,74,42],['cemara',1145,598,72,44],['cemara',1190,571,74,44],['cemara',893,652,64,40],['cemara',926,652,76,46],['cemara',988,654,72,44],['cemara',1172,642,74,46],['cemara',1213,631,76,44],['perduG',1256,618,32,26],['perduG',1436,538,28,24],['perduG',1433,497,20,20],
 // kemah 1
 ['tiang',893,132,36],['tiang',917,127,49],['kabel',893,98,917,82,3],['tenda',955,133,1],['tenda',1067,135,-1,BIRU],['kayu',1005,90,0,54,14],['tunggul',993,113,12],['ransel',1028,118],['ransel',1082,151,'#8d4a2e'],['tunggul',985,144],['tunggul',1030,144],['api',1007,163],['kayu',974,177,28,30,12],['kayu',1040,177,152,30,12],['tumpuk',1087,181],['tumpuk',943,206,.8],['tunggul',1127,123,10],
 ['warung',1098,297,1],['peti',1074,296],['tiang',1136,268,46],['kabel',1112,240,1136,224,2],['ranting',1050,287],['ranting',1151,264],
 // kemah 2
 ['tenda',1257,151,1,ZAITUN],['ransel',1284,126,'#465a86'],['tiang',1288,117,46],['tiang',1341,114,42],['kabel',1288,74,1341,74,4],['kursi',1315,116],['warung',1377,142,-1],['peti',1399,143],['tiang',1443,160,44],['kabel',1398,102,1443,117,4],['tenda',1411,179,-1,HIJAU],['api',1322,169],['tunggul',1304,148],['tunggul',1287,162],['tunggul',1358,170],['tunggul',1347,192],['tunggul',1325,205],['tunggul',1243,183,15,1],['silang',1290,188],['meja',1379,223,1],['batu',1418,206,14],
 // kemah 3
 ['api',1160,319],['kayu',1127,296,152,30,12],['kayu',1193,295,28,30,12],['kayu',1124,333,28,30,12],['kayu',1197,333,152,30,12],['kayu',1161,350,0,33,12],['ransel',1206,353,'#3560a8'],['batu',1218,339,9],['batu',1216,284,17],['batu',1228,288,11],
 // tenda di bawah pohon besar
 ['kabel',940,364,1003,364,5],['tenda',1062,407,-1,ZAITUN],['tumpuk',1048,442],['tunggul',1037,444,10],['tunggul',1115,427,14,1],['tumpuk',947,396,.6],
 // kemah 4
 ['tenda',1109,531,-1,BIRU],['api',1048,552],['kayu',1010,564,30,30,12],['kayu',1049,580,0,33,12],['tunggul',1031,524,14,1],['tunggul',1071,516,13],['tunggul',1071,534],['batu',1086,570,15],['batu',1123,561,11],['tunggul',1109,616,13,1],
 // kemah 5
 ['tiang',1250,468,44],['tiang',1299,455,41],['kabel',1250,428,1299,418,4],['kabel',1299,420,1330,432,1],['kursiM',1277,465,1],['papan',1314,467],['warung',1354,485,-1],['peti',1383,485],['tiang',1418,491,41],['tiang',1446,512,41],['kabel',1386,448,1418,454,3],['kabel',1418,458,1446,474,3],['api',1334,527],['tunggul',1311,505],['tunggul',1293,526],['tunggul',1368,520],['tunggul',1377,533],['tunggul',1360,548],['tunggul',1304,547],['tunggul',1324,565,14,1],['meja',1238,537,1],['bekal',1240,538],['meja',1409,521,-1],['kursiM',1370,577,1],['kayu',1380,583,-18,30,6],['tenda',1273,590,1,HIJAU],
 // batang besar di tepi hutan
 ...[[974,63],[1295,68],[1356,56],[1048,60]].map(([x,y])=>['hutan',x,y,44,14,1]),...[[902,72],[946,83],[1020,68],[1072,82],[1118,103],[1155,124],[1207,129],[1238,105],[1267,91],[1331,71],[1378,82],[1421,105],[1428,321],[1470,321],[1325,427],[1371,425],[1415,451]].map(([x,y],i)=>['hutan',x,y,50,14+i%3]),
 ['tunggul',1408,339,15,1],['perduG',1390,324,18,18],
];
/* ---------- PERLUASAN: jalur baru di kiri Online World (coffee shop, gym, sasana tinju) dan di kanan Offline World (air terjun, kolam, dermaga, pondok kayu).
   Peta lama digambar utuh lalu digeser L1 ke kanan; semua koordinat lama dipindah lewat X(). Koordinat di bawah ini sudah koordinat dunia baru. */
const L1=312,L2=424,OW=1496,TX=L1+OW,WB=TX+L2,X=x=>x+L1;
const kotakIsi=(l,f)=>l.forEach(a=>f(...a));
function rumputJalur(x0,w,seed){const r=rng(seed);R(x0,0,w,H,'#5a9340');bintik(x0,0,w,H,w*H/18.4,['#4f8236','#629743','#669c45','#52873a','#6ea34b'],r,1.7,1);
  for(let i=0;i<w*H/120;i++)R(x0+r()*w,r()*H,1.7,1,r()<.5?'rgba(120,180,90,.3)':'rgba(18,60,40,.3)');
  for(let i=0;i<w*H/1100;i++){const x=x0+r()*w,y=r()*H,k=pick(r,['#3b7434','#79ad52','#2f6636']);for(let j=-2;j<3;j++)Ln([[x+j*1.5,y],[x+j*2.3,y-3-r()*3]],k,.9)}
  for(let i=0;i<w*H/4200;i++){const x=x0+r()*w,y=r()*H,k=pick(r,['#ffffff','#f5f3df','#ffe682','#cfe0ff']);for(let j=0;j<3+r()*4;j++){const a=x+r()*12,b=y+r()*8;R(a-.8,b,2.6,1,k);R(a,b-.8,1,2.6,k)}}}
/* pelataran batu seperti di taman, untuk daftar kotak [x,y,w,h] */
function paving(l,x0,x1,seed){const r=rng(seed),all=f=>l.forEach(a=>f(...a));
  all((x,y,w,h)=>R(x-4.5,y-4.5,w+9,h+9,'#5c5d52'));all((x,y,w,h)=>R(x-3.5,y-3.5,w+7,h+7,'#bcb8ab'));all((x,y,w,h)=>R(x-.7,y-.7,w+1.4,h+1.4,'#77766a'));
  clip(()=>{c.beginPath();all((x,y,w,h)=>c.rect(x,y,w,h))},()=>{R(x0,0,x1-x0,H,'#878474');
    for(let y=-1,k=0;y<H;y+=5.25,k++)for(let x=x0-14+(k%2)*6.2,w;x<x1;x+=w){w=12.4+(r()<.2?r()*3-1.5:0);R(x,y,w-.9,4.4,pick(r,['#aaa597','#aea99c','#b2ada0','#a5a092','#b6b1a5','#a8a395']));R(x,y,w-.9,.8,'rgba(255,252,240,.16)')}
    bintik(x0,0,x1-x0,H,(x1-x0)*14,['rgba(90,88,74,.18)','rgba(255,255,245,.14)'],r,1.6,1)})}
/* jalan tanah: garis tebal bertepi rumput, sama seperti tanah kemah */
/* daftar [titik, lebar, seed]; semua tepi digambar dulu supaya cabang jalan menyatu */
function jalanTanah(L){const Q=L.map(([l,w,s])=>[mulus(l,2,0),w,s]);c.lineJoin=c.lineCap='round';for(const [k,d] of [['#3f7033',11],['#6f6238',8.4],['#a98a5a',6],['#a98a5a',0]])for(const [p,w] of Q){path(p,0);c.strokeStyle=k;c.lineWidth=w+d;c.stroke()}
  for(const [p,w,seed] of Q){const r=rng(seed);along(p,1.1,(x,y,a,b)=>{const d=(r()-.5)*w;R(x+b*d,y-a*d,2+r()*2,1,pick(r,['#b39463','#a08151','#b89a6a','#9a7b4d','#ad8e5e']));if(r()<.08){const e=(r()-.5)*w*.8;R(x+b*e,y-a*e,3+r()*3,1.6,'#8d7046');R(x+b*e,y-a*e-.8,2+r()*2,.9,'#c9ad7c')}
    if(r()<.5)for(const s of [1,-1]){const d=w/2+3.2+r()*1.8;R(x+b*d*s-1,y-a*d*s-1,2,2+r()*1.4,pick(r,['#5c9140','#6a9d48','#4c7f38','#7b6b40']))}})}}
/* air: kolam dan danau, bertepi batu */
function genang(p,seed,batu=1){const r=rng(seed);path(p);c.fillStyle='#2f6a83';c.fill();clip(()=>path(p),()=>{const xs=p.map(a=>a[0]),ys=p.map(a=>a[1]),x=Math.min(...xs),y=Math.min(...ys),w=Math.max(...xs)-x,h=Math.max(...ys)-y;
    const g=c.createLinearGradient(0,y,0,y+h);g.addColorStop(0,'rgba(20,50,74,.5)');g.addColorStop(.4,'rgba(55,113,138,0)');g.addColorStop(1,'rgba(90,150,165,.3)');R(x,y,w,h,g);
    for(let i=0;i<w*h/26;i++)R(x+r()*w,y+r()*h,2+r()*5,1,pick(r,['#2f667e','#41809a','#2c6079','#4b8ba3']));for(let i=0;i<w*h/300;i++){const a=x+r()*w,b=y+r()*h,l=2+r()*5;R(a,b,l,1,'#86b9c8');if(r()<.5)R(a+l-1,b-1,2.4,1,'#a9d2db')}});
  Ln([...p,p[0]],'#1f5068',4);Ln([...p,p[0]],'#8fc3cf',2);if(batu)along([...p,p[0]],5.5,(x,y)=>{if(r()<.55){const e=2+r()*3;E(x+(r()-.5)*3,y+(r()-.5)*2,e,e*.7,pick(r,['#7d7f78','#8e8f86','#6a6c66','#9a9b92']),'#3d4145',.8)}if(r()<.25)R(x-1,y-4-r()*3,2,4,pick(r,['#4c7f38','#6a9d48']))})}
const tepiBulat=(cx,cy,rx,ry,n,seed,k=.08)=>{const r=rng(seed);return [...Array(n)].map((_,i)=>{const t=i/n*6.283,f=1+(r()-.5)*k*2;return [cx+Math.cos(t)*rx*f,cy+Math.sin(t)*ry*f]})};
function karet(x,y,w,h){const r=rng(x+y);R(x,y,w,h,'#3a3f4c');for(let b=y;b<y+h;b+=12)for(let a=x;a<x+w;a+=12)R(a,b,11.2,11.2,pick(r,['#3d4250','#383d4a','#41465a','#3b404e']));bintik(x,y,w,h,w*h/9,['#525868','#2e323d','#5d6476'],r,1,1);const g=c.createLinearGradient(0,y,0,y+12);g.addColorStop(0,'rgba(20,24,36,.5)');g.addColorStop(1,'rgba(20,24,36,0)');R(x,y,w,12,g)}
function tulisan(t,x,y,k='#fff3d6',s=8,bg='#2b2233'){c.font=`800 ${s}px "Sofia Sans Semi Condensed","Segoe UI",sans-serif`;c.textAlign='center';c.textBaseline='middle';const w=c.measureText(t).width+8;B(x-w/2,y-s*.7,w,s*1.4,bg,'#140f18',1);c.fillStyle=k;c.fillText(t,x,y+.5)}
/* kanopi hutan: isi gelap dan gerumbul daun di tepinya */
function kanopiJalur(p,seed){const r=rng(seed);P(p,'#17301f');clip(()=>path(p),()=>{const xs=p.map(a=>a[0]),ys=p.map(a=>a[1]),x=Math.min(...xs),y=Math.min(...ys),w=Math.max(...xs)-x,h=Math.max(...ys)-y;for(let i=0;i<w*h/90;i++){const a=x+r()*w,b=y+r()*h,e=5+r()*9;E(a,b,e,e*.8,pick(r,['#1d3a26','#234530','#1a3322','#2a4f35']))}});
  along([...p,p[0]],4,(x,y)=>{for(let k=0;k<2;k++){const a=x+(r()-.5)*8,b=y+(r()-.5)*8,e=4+r()*6;E(a,b+1.5,e,e*.75,'#12261a');E(a,b,e,e*.75,pick(r,['#2f5d3a','#3f7a44','#356b3e','#4a8a4a']));E(a-e*.3,b-e*.3,e*.4,e*.3,pick(r,['#5c9a52','#4f8c48']))}})}
const JALUR_SIAP=Promise.resolve();
/* ---------- jalur kiri digambar lewat kode (x 0..L1): pelataran batu, petak rumput, coffee shop, gym, sasana tinju ---------- */
const KEBUN1=[[[-9,-9],[330,-9],[330,42],[38,42],[38,306],[-9,306]],[[-9,345],[37,345],[37,402],[8,402],[8,482],[37,482],[37,612],[-9,612]],
  [[-9,612],[330,612],[330,660],[-9,660]],[[244,430],[300,430],[300,500],[244,500]]];
function kebun1(){const r=rng(17);for(const p of KEBUN1){c.lineJoin='miter';path(p);c.strokeStyle='#5c5d52';c.lineWidth=2;c.stroke();c.fillStyle='#558a39';c.fill();
  clip(()=>path(p),()=>{const xs=p.map(a=>a[0]),ys=p.map(a=>a[1]),x=Math.min(...xs),y=Math.min(...ys),w=Math.max(...xs)-x,h=Math.max(...ys)-y;bintik(x,y,w,h,w*h/6,['#4c7f34','#649a43','#70a64c'],r);path(p);c.strokeStyle='#4a5c35';c.lineWidth=8;c.stroke();c.strokeStyle='#bcb8ab';c.lineWidth=6;c.stroke()})}}
const KW='#2a2e36',KJ='#c8ccd2',MJ='#c38a52';
/* ubin persegi: warna acak dari daftar, garis nat, bayang tipis di bawah dinding */
function ubin(x,y,w,h,s,cols,nat){const r=rng(x*5+y);clip(()=>{c.beginPath();c.rect(x,y,w,h)},()=>{for(let b=y;b<y+h;b+=s)for(let a=x;a<x+w;a+=s)R(a,b,s,s,pick(r,cols));bintik(x,y,w,h,w*h/14,['rgba(255,255,255,.08)','rgba(0,0,0,.08)'],r,1.4,1);for(let a=x;a<x+w;a+=s)R(a,y,.8,h,nat);for(let b=y;b<y+h;b+=s)R(x,b,w,.8,nat);const g=c.createLinearGradient(0,y,0,y+9);g.addColorStop(0,'rgba(40,45,60,.4)');g.addColorStop(1,'rgba(40,45,60,0)');R(x,y,w,9,g)})}
/* meja bundar dengan kursi kayu kiri-kanan */
function mejaKafe(x,y,kursi=1){const K='#3a2416';E(x+1,y+5,11,4,'rgba(40,40,45,.25)');
  if(kursi)for(const s of [-1,1]){const X=x+s*13;RR(X-4.5,y-6,9,10,2.5,'#a8713f',K,1.1);R(X-3,y-4.5,6,1.4,'#c79055');RR(X-5,y-8,10,3.4,1.5,'#7e4f2a',K,.9)}
  E(x,y,9.5,7.2,'#9a6234',K,1.2);E(x,y-1,8.4,6,MJ);E(x-2,y-2.5,4,2.2,'#d9a46a');R(x-.8,y+6,1.6,3,'#4a2e1a')}
function tanamanBox(x,y,w,h){B(x,y,w,h,'#bdb8ad','#4a4a48',1);R(x+2,y+2,w-4,h-4,'#5a3a24');for(let i=0;i<Math.max(2,h/7);i++)rimbun(x+w/2,y+5+i*(h-8)/Math.max(1,h/7-1),w/2-1.5,4.5,x+y+i,undefined,'#163d22')}
function kafe(){const [x,y,w,h]=[68,71,195,151],r=rng(23);
  R(x,y,w,h,TG);R(x+2,y+2,w-4,h-4,TB);ubin(x+4,y+29,w-8,h-37,9.4,['#cbc5b8','#c6c0b2','#d0cabd','#c3bdaf'],'#aaa496');
  // dinding belakang krem, papan menu, rak, lukisan
  R(x+4,y+4,w-8,25,'#ece3cf');R(x+4,y+4,w-8,2,'#fff8e8');R(x+4,y+27,w-8,2,'#cbbd9f');
  B(100,77,40,15,'#262a31',TG);for(let i=0;i<4;i++){R(104,80+i*3,14,1,'#d9d6c8');R(122,80+i*3,14,1,'#d9d6c8')}R(103,78,34,1.2,'#f0c86a');
  B(143,82,10,9,'#8a5a33',TG);for(let i=0;i<3;i++)R(144.5+i*3,83.5,2,3,pick(r,['#e0c36a','#d96b4a','#7fb0c8']));
  B(163,79,10,13,'#e9e2d0',TG);R(165,81,6,9,'#6f9bb5');R(165,86,6,4,'#6b8f4a');
  B(193,84,28,4,'#8a5a33',TG);for(const a of [197,205,213])rimbun(a,81,3.4,3.2,a);
  // lemari minuman dan rak makanan ringan
  B(224,74,14,40,'#2b323c',TG);R(226,76,10,36,'#5f9aa1');for(let j=0;j<6;j++)for(let i=0;i<3;i++)R(227+i*3,78+j*5.6,2,4,pick(r,['#e05a4a','#f0c84a','#7ac06a','#f2f2f2','#4a8ad0']));R(226,76,2,36,'rgba(255,255,255,.35)');
  B(242,74,14,33,'#2f5a40',TG);R(244,76,10,29,'#7fb08a');for(let j=0;j<5;j++)R(245,78+j*5.5,8,3,pick(r,['#3f7a4a','#5f9a5a','#e0d07a']));
  B(244,107,14,20,'#3a4250',TG);for(let j=0;j<3;j++)for(let i=0;i<3;i++)R(245.5+i*4,109+j*6,3,4,pick(r,['#e07a3a','#f0d04a','#5a8ad0','#d04a6a']));
  // mesin kopi dan meja bar belakang
  B(83,84,13,26,'#9ba3ae',TG);R(85,87,9,6,'#5d6470');R(86,95,7,2,'#2d3138');E(89.5,103,3,2,'#2d3138');
  B(100,99,64,19,'#e9e5db',TG);R(100,110,64,8,'#7b4b2c');R(100,110,64,1.2,'#a46a3e');for(const a of [104,117,130,145])B(a,100,9,8,pick(r,['#7d858f','#5f6670','#9aa2ac']),TG,.8);
  B(71,104,12,42,'#e9e5db',TG);R(77,104,6,42,'#7b4b2c');B(72,108,8,7,'#9aa2ac',TG,.8);B(72,124,8,8,'#7d858f',TG,.8);
  // meja kasir putih melengkung
  P([[97,118],[160,118],[160,100],[173,100],[173,131],[168,140],[97,140]],'#7b4b2c',TG,1.2);P([[97,118],[160,118],[160,100],[173,100],[173,126],[166,129],[97,129]],'#f2efe8',TG,1.1);R(97,128,70,1.2,'#a46a3e');
  for(const [a,b] of [[104,120],[121,121],[143,120],[163,107]])B(a,b,8,5,pick(r,['#4a525e','#30353e','#8a929c']),TG,.7);
  // dinding depan rendah dengan dua pintu
  for(const [a,b] of [[x,128],[150,175],[195,x+w]])B(a,214,b-a,6,TB,TG);R(128,215,22,5,'#d9d5cc');R(175,215,20,5,'#d9d5cc');
  for(const [a,b] of [[95,168],[140,168],[218,150],[202,118],[190,192],[238,192]])mejaKafe(a,b);
  // tanaman dalam ruang
  D.pot(183,110,'b','#c9c3b5');D.pot(250,150,'b','#c9c3b5');D.pot(78,206,'b','#c9c3b5');
  tanamanBox(262,124,13,28);tanamanBox(262,184,13,26)}
function gym(){const [x,y,w,h]=[68,271,188,134],r=rng(29);
  R(x,y,w,h,TG);R(x+2,y+2,w-4,h-4,TB);ubin(x+4,y+26,w-8,h-32,16.5,['#4b505b','#474c57','#4e5460','#454a55'],'#33373f');
  R(x+4,y+4,w-8,22,'#dfe3e8');R(x+4,y+24,w-8,2,'#aab2bd');kaca(115,275,60,19,4);
  B(91,282,11,12,'#e8eaee',TG);R(93,284,7,8,'#7d8a9a');R(93,288,7,4,'#5d7a5a');B(186,282,15,8,'#f4f4f4',TG,.8);for(let i=0;i<3;i++)R(188+i*4,284,2.6,4,i%2?'#3a4a8a':'#c94040');
  // treadmill
  for(const a of [111,135,159]){B(a,293,18,30,'#2d323b',TG);R(a+3,301,12,20,'#1b1e24');for(let j=0;j<6;j++)R(a+3,302+j*3.3,12,.6,'#2c3038');B(a+1,293,16,6,'#4a5260',TG,.8);R(a+5,294.5,8,2.6,'#79c4dc');R(a-1,299,1.6,12,KJ);R(a+17.4,299,1.6,12,KJ)}
  // rak dumbel
  B(180,297,26,20,'#4b525e',TG);for(let j=0;j<3;j++)for(let i=0;i<3;i++){const X=184+i*8,Y=301+j*6;R(X-2,Y,6,1.2,KJ);E(X-2,Y+.6,1.6,2.2,'#1d2026');E(X+4,Y+.6,1.6,2.2,'#1d2026')}
  // rak beban
  for(const a of [214,245])B(a,283,3,38,'#b8bec7',TG,.9);R(214,283,34,3,'#b8bec7');R(214,316,34,2,'#8b929c');R(209,300,44,2,KJ);for(const a of [210,250]){RR(a-2,295,4,12,1,'#1d2026',TG,.8)}RR(223,305,16,11,2,KW,TG,.8);
  // mesin di sisi kiri
  B(74,296,22,30,'#3a404b',TG);E(85,301,4,4,'#22252b',KJ,1.5);Ln([[85,305],[85,322]],KJ,1);RR(79,318,12,6,2,KW);
  B(74,334,28,16,'#5a616d',TG);RR(77,337,14,9,2,KW);Ln([[93,336],[100,342],[93,348]],KJ,1.6);
  B(74,360,22,28,'#3a404b',TG);RR(77,364,16,8,2,KW);E(85,380,5,4,'#22252b',KJ,1.4);
  // bangku miring, palang dip, dumbel di lantai
  P([[211,361],[240,344],[246,350],[217,367]],KW,'#111318',1.2);Ln([[214,366],[214,372]],KJ,2);Ln([[242,351],[242,358]],KJ,2);Ln([[216,372],[244,358]],KJ,1.4);
  for(const a of [121,135])B(a,360,2.4,26,KJ,TG,.7);R(118,368,22,2,KJ);R(118,380,22,2,KJ);
  R(183,378,24,2,KJ);for(const a of [182,185,203,206])RR(a-1.4,374,2.8,10,1,'#1d2026');
  B(222,372,23,15,'#4b525e',TG,.9);for(let i=0;i<3;i++)E(227+i*6,379,2.4,2.4,'#1d2026');
  // dinding depan dengan pintu tengah
  for(const [a,b] of [[x,135],[190,x+w]])B(a,400,b-a,5,TB,TG)}
function sasana(){const [x,y,w,h]=[68,450,171,137],r=rng(31),KK='#24160f';
  R(x,y,w,h,TG);R(x+2,y+2,w-4,h-4,TB);ubin(x+4,y+20,w-8,h-26,16.5,['#4b505b','#474c57','#4e5460','#454a55'],'#33373f');R(x+4,y+4,w-8,16,'#dfe3e8');R(x+4,y+18,w-8,2,'#aab2bd');
  // rangka kayu samsak
  const kaki=(a,b,t)=>{Ln([[a-11,b+30],[a,b],[a+11,b+30]],KK,3.6);Ln([[a-11,b+30],[a,b],[a+11,b+30]],'#9a6a3c',2);Ln([[a-7,b+18],[a+7,b+18]],'#9a6a3c',1.6)};
  kaki(88,470);kaki(219,470);RR(84,476,8,18,3,'#3a3f4c',TG,1);RR(215,476,8,18,3,'#d9d2c0',TG,1);
  B(118,471,68,3,'#9a6a3c',KK,1);for(const a of [119,183])B(a,471,3,30,'#8a5a33',KK,1);
  [['#3f5f8f',125],['#b83a30',140],['#c9473a',155],['#3f5f8f',171]].forEach(([k,a])=>{Ln([[a,474],[a,478]],'#9aa0a8',1);RR(a-4,478,8,20,3,k,'#1b1e27',1);R(a-3,480,2,16,'rgba(255,255,255,.18)');R(a-4,484,8,1.4,'rgba(0,0,0,.25)')});
  B(196,461,11,6,'#f4f4f4',TG,.7);R(198,463,7,2,'#c94040');RR(196,480,5,14,2,'#e98aa0',TG,.8);
  // ring tinju
  B(108,490,80,72,'#2f4a7a',TG,1.2);R(114,496,68,60,'#e9dcc0');R(114,496,68,4,'rgba(80,60,40,.25)');R(114,548,68,8,'#c9b896');
  for(const [k,d] of [['#c0392b',0],['#f4f4f4',3],['#c0392b',6]]){Ln([[111,493+d],[185,493+d]],k,1.4);Ln([[111,550+d],[185,550+d]],k,1.4)}
  for(const [a,k] of [[110,'#f4f4f4'],[113,'#c0392b'],[183,'#c0392b'],[186,'#f4f4f4']])Ln([[a,494],[a,558]],k,1);
  for(const [a,b,k] of [[109,490,'#c0392b'],[187,490,'#3f6fb5'],[109,557,'#c0392b'],[187,557,'#3f6fb5']]){RR(a-3,b-6,6,12,2,k,'#1b1e27',1);R(a-2,b-5,2,10,'rgba(255,255,255,.3)')}
  // matras merah biru, kettlebell, alat dayung
  [['#c0392b',200,518],['#3f6fb5',217,518],['#3f6fb5',200,537],['#3f6fb5',217,537]].forEach(([k,a,b])=>B(a,b,17,19,k,'#1b1e27',.8));
  E(212,568,5,4.4,'#b83a30','#1b1e27',1);E(212,563,2.6,2,null,'#1b1e27',1.4);
  Ln([[76,548],[94,578]],KJ,2);Ln([[76,562],[92,552]],KJ,1.6);RR(80,557,8,6,2,KW);E(78,548,3,3,null,KJ,1.4);
  B(x,583,w,4,TB,TG)}
function dasar1(){paving([[-9,43,321,569]],-9,L1,13);kebun1();kafe();gym();sasana()}
D.payung=(x,y)=>{const r=rng(x+y);if(!polos)E(x+4,y-2,17,6,'rgba(40,40,45,.25)');Ln([[x,y-4],[x,y-14]],'#6b6f78',1.4);const k=[];for(let i=0;i<8;i++){const a=i/8*6.283;k.push([x+Math.cos(a)*16,y-14+Math.sin(a)*12])}
  P(k,'#efe6cf','#6a6152',1.2);for(let i=0;i<8;i++){const [a,b]=k[i],[d,e]=k[(i+1)%8];P([[x,y-14],[a,b],[d,e]],i%2?'#f6efdc':'#e2d7bb')}for(const [a,b] of k)Ln([[x,y-14],[a,b]],'#b8ab8c',.7);E(x,y-14,2,1.6,'#8a7f66')};
D.speedbag=(x,y)=>{if(!polos)E(x+1,y,6,2,'rgba(20,24,36,.35)');E(x,y-1,5,2.4,'#3a3f4c',KW,1);Ln([[x,y-2],[x,y-20]],KJ,2);E(x,y-24,5.4,5.4,'#c0392b','#1b1e27',1.2);E(x-1.6,y-26,1.8,1.4,'#e8836f')};
/* jalan setapak dari dua lapangan kemah kanan menembus hutan ke jalur baru */
const KORIDOR=[[[L1+1356,182],[L1+1400,190],[L1+1450,200],[TX-6,206],[TX+34,208]],[[L1+1356,524],[L1+1400,532],[L1+1450,542],[TX-6,548],[TX+34,550]]];
const dekatGaris=(l,x,y)=>{let m=1e9;for(let i=1;i<l.length;i++){const [a,b]=l[i-1],[d,e]=l[i],u=d-a,v=e-b,t=Math.max(0,Math.min(1,((x-a)*u+(y-b)*v)/(u*u+v*v)));m=Math.min(m,Math.hypot(x-a-u*t,y-b-v*t))}return m};
function koridor(){const r=rng(83);for(const L of KORIDOR){const p=mulus(L,2,0);c.lineJoin=c.lineCap='round';
  clip(()=>{c.beginPath();c.rect(0,0,L1+W+3,H)},()=>{for(const [k,w] of [['#12261a',44],['#2f5d3a',38],['#4b7d38',32],['#558a3c',26]]){path(p,0);c.strokeStyle=k;c.lineWidth=w;c.stroke()}});
  along(p.filter(a=>a[0]<L1+W),3,(x,y,a,b)=>{for(const s of [1,-1]){const d=16+r()*4,e=4+r()*5;E(x+b*d*s,y-a*d*s,e,e*.8,pick(r,['#2f5d3a','#3f7a44','#356b3e']))}if(r()<.4)bintik(x-10,y-10,20,20,5,['#4f8236','#629743','#3b6a33'],r)})}
  jalanTanah(KORIDOR.map((l,n)=>[l,12,97+n]))}
/* api unggun tetap digambar lengkap (batu dan kayu bakar) walau dekat koridor, karena nyalanya selalu digambar */
const DIKORIDOR=a=>a[0]!='api'&&a[1]>1300&&KORIDOR.some(l=>dekatGaris(l,a[1]+L1,a[2])<26);
const NAV1=atob('AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAACA3////8H/////4BEAAH7wAAAAPzgAAAAeHAAAAA8OAACABxcAAOCDO6BB8MFx8ODw4A7QfHxwBOA/Prj/f5Af3Ps++A8OBD//BxeC//+D2+f//8H5f/v44Pg/AHhwfh4APDgAHwAfPIEPgA++3u/xB/////+D/////8H/////4P///3/wgACAP3gAACAfHAAAEA8OAACIBwcAAMSDAwAA4u9hAgj5/3hDvv9/iOS//7///98fX///7Q8P/D/MB8fzH8aD4/n/48Hx/BLx4Hh+gHjwAD5APHgAHwAeHsAfAI/////PB//////7////4eX////g4AEAIGB8AMABIDgAYAAQHgAQAAgPAAgABAf4DwCCA4A8AMEBAP7/4AAA/39wAIDgPzgAQPAfHAAg/A8OAAACBgcAAACCAwAAAMEBAACA4AEAAGDwAACAP/j///8fPI4//wgehg8/BAAAAAAAAAAAAAAAAAAA'),NAV2=atob('AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAGwAAAAAAOAHAAAAAAA8AAAAAACAOwAAAAAAEAYQAAAAAMIABgAAAMA/4MAAAAD4AxgOAAAA/wD/AQAA4P+5MwAAAPz/eQAAAID//w8AAADwzf8AAAAAAv0HAAAAAID/AAAAAADQDwAAAAAA+gEAAAAAwD8AAAAAAPwHeAAAAMD/gQcAAADGc3wAAAB8/PwBAACA7r8fAAAA8N/+AwAAAL7D/wEAAIDDjD8AAADw+Tk/AAAA/uFnfwAAgD98RB8AAPj/DfgBAAD8PwE/AACA/yfABgAAYH8A+AAAAOQPAD4AAID/AYADAADgPwD4AAAQ+A8AfwAABn8AoB8AQPg/APgDANj/DwD/AwD//wHwfwDg//6A/x8A/I///v8PgP/x//87AfA//P8ffgAmg///AAvAQdD/BwAAOADy/wAAAAMA/h8AAOAgwN8DAABwB/BxAACAfwA+DgAA8A/AhwAAAH4AeDAAAMAfAAYeAAD4AwDAAAAAfwAAAAAA4A8AAAAAAAwAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA='),bit=(s,k)=>s.charCodeAt(k>>3)>>(k&7)&1;
function lewat(x,y){const j=Math.floor(y/8);if(j<0||j>=80)return 0;
  if(x<0)return x>=-L0?lewat0(x+L0,y):0;
  if(x<L1){const i=Math.floor(x/8);return i>=0&&i<39?bit(NAV1,j*39+i):0}
  if(x>=WB-100&&x<WR&&lewat3(x-WB,y))return 1;if(x>=WB)return 0;
  if(x>=TX){const i=Math.floor((x-TX)/8);return i<53?bit(NAV2,j*53+i):0}
  return x>L1+1330&&KORIDOR.some(l=>dekatGaris(l,x,y)<10)?1:0}
/* titik datang: sel jalan terdekat dari titik yang diminta */
function dekatJalan(x,y){for(let d=0;d<12;d++)for(let a=-d;a<=d;a++)for(let b=-d;b<=d;b++){if(Math.max(Math.abs(a),Math.abs(b))!=d)continue;const p=Math.floor(x/8+a)*8+4,q=Math.floor(y/8+b)*8+4;if(lewat(p,q))return [p,q]}return [x,y]}
/* ---------- jalur kanan digambar lewat kode: bentuk jalan, kolam, tebing, dan tepi hutan dijiplak dari ilustrasi acuan ----------
   P2 ditulis dalam koordinat lokal jalur kanan (x 0..424), lalu ditambah TX. */
const P2={jalan:[[[0,190],[16,192],[23,201],[42,204],[50,209],[81,207],[85,210],[92,210],[101,218],[110,220],[112,222],[113,229],[129,229],[131,231],[142,231],[145,233],[145,239],[136,258],[136,268],[138,269],[138,273],[135,275],[124,275],[124,282],[131,289],[145,295],[150,300],[150,312],[145,314],[145,321],[150,321],[150,323],[168,323],[168,327],[165,330],[164,338],[162,339],[159,350],[153,359],[136,360],[131,366],[127,368],[120,368],[117,372],[108,374],[105,377],[105,385],[111,390],[111,395],[102,400],[104,416],[102,419],[97,420],[94,423],[94,433],[98,437],[109,442],[117,443],[119,452],[123,454],[125,460],[129,461],[133,467],[143,472],[153,473],[159,481],[166,484],[186,483],[193,479],[200,479],[210,475],[211,471],[229,471],[229,461],[245,461],[250,456],[250,453],[254,450],[260,449],[266,442],[278,442],[278,449],[297,449],[297,455],[290,461],[286,463],[268,464],[263,467],[261,474],[233,474],[233,524],[229,524],[224,521],[223,507],[217,503],[217,496],[214,492],[194,494],[181,502],[177,502],[173,499],[162,500],[156,494],[152,493],[131,493],[127,488],[120,486],[119,481],[116,479],[116,473],[114,472],[113,465],[107,461],[99,461],[96,456],[71,454],[56,461],[45,473],[33,473],[25,482],[8,484],[0,487],[0,465],[17,463],[28,454],[45,453],[49,449],[50,438],[54,434],[65,431],[69,428],[71,423],[71,411],[81,403],[81,389],[78,387],[75,378],[67,372],[57,372],[55,370],[55,364],[52,362],[45,362],[33,357],[33,355],[25,347],[25,339],[22,337],[21,331],[26,326],[36,326],[39,324],[40,309],[43,306],[49,306],[49,303],[54,303],[54,306],[62,306],[67,303],[67,296],[63,296],[64,285],[67,282],[74,281],[80,277],[89,277],[89,286],[96,286],[96,279],[92,279],[92,276],[101,268],[101,257],[106,253],[106,242],[102,237],[95,236],[93,233],[84,233],[80,230],[80,228],[71,228],[70,225],[53,226],[46,223],[18,224],[11,218],[10,214],[5,211],[4,206],[0,206],[0,191]],[[10,530],[15,530],[20,537],[24,537],[28,543],[28,546],[42,557],[41,563],[39,564],[39,574],[33,574],[26,577],[22,581],[15,582],[11,586],[11,591],[9,594],[0,594],[0,535],[10,535],[10,531]]],air:[[314,37],[319,39],[320,48],[329,49],[329,53],[335,57],[335,60],[331,62],[321,74],[317,75],[315,78],[312,79],[308,93],[306,93],[298,103],[295,148],[295,183],[297,185],[297,191],[299,191],[299,194],[303,197],[306,205],[308,205],[309,207],[318,208],[319,220],[321,222],[324,222],[329,225],[340,225],[344,228],[346,232],[347,236],[342,237],[341,241],[337,242],[337,249],[339,249],[341,252],[340,261],[337,265],[337,270],[339,276],[342,279],[342,282],[337,284],[335,290],[325,298],[313,300],[307,299],[307,301],[297,301],[297,298],[292,298],[289,302],[286,302],[286,308],[290,309],[290,320],[288,322],[283,322],[283,327],[268,326],[257,332],[254,328],[247,328],[247,325],[236,325],[237,336],[232,338],[230,336],[226,336],[225,328],[222,327],[221,323],[214,322],[212,318],[205,318],[204,316],[206,313],[208,313],[208,308],[206,308],[208,304],[213,303],[215,301],[217,302],[218,306],[224,306],[224,297],[227,293],[231,292],[232,290],[237,290],[237,295],[243,296],[243,276],[235,274],[232,271],[226,269],[225,267],[222,267],[218,263],[217,258],[212,258],[212,265],[207,267],[205,270],[201,270],[200,265],[203,263],[203,255],[191,256],[191,254],[179,253],[179,251],[186,249],[201,249],[202,243],[209,243],[210,235],[199,235],[199,239],[196,239],[196,242],[191,243],[181,242],[180,244],[159,244],[159,239],[157,239],[157,237],[152,237],[151,242],[149,242],[151,236],[162,234],[162,232],[166,232],[166,235],[172,238],[180,237],[180,229],[177,227],[171,227],[168,229],[170,225],[172,225],[175,222],[179,222],[180,217],[182,217],[183,219],[183,224],[190,224],[192,219],[197,219],[201,216],[208,214],[207,205],[203,202],[202,199],[205,199],[213,195],[215,191],[218,189],[228,190],[232,188],[236,183],[244,183],[247,178],[253,176],[254,123],[257,100],[263,93],[263,91],[265,91],[272,85],[275,79],[283,77],[284,73],[286,72],[284,59],[290,56],[296,50],[300,49],[304,43],[314,38]],tajuk:[[[-30,-40],[470,-40],[470,251],[402,251],[401,240],[397,232],[383,214],[384,206],[392,193],[392,176],[404,154],[403,109],[394,98],[377,98],[374,95],[373,76],[366,61],[354,49],[341,41],[323,19],[296,19],[292,22],[286,20],[260,20],[254,26],[247,42],[243,37],[217,37],[212,44],[210,58],[206,64],[202,66],[174,67],[158,74],[143,84],[133,87],[125,99],[124,125],[119,119],[109,113],[109,84],[98,78],[74,78],[70,66],[65,59],[39,59],[36,65],[36,91],[33,92],[26,87],[21,82],[23,42],[21,37],[14,31],[-30,31],[-30,1]],[[470,324],[470,690],[188,690],[188,623],[192,620],[198,617],[222,617],[251,601],[255,601],[282,616],[314,616],[333,610],[342,605],[364,580],[379,570],[402,543],[407,530],[407,505],[405,498],[394,486],[391,476],[385,467],[387,461],[387,439],[391,427],[392,370],[381,346],[391,338],[470,325]]],tebing:[[[168,84],[186,78],[206,80],[230,86],[257,86],[259,196],[238,203],[214,194],[192,186],[170,178]],[[299,98],[318,102],[340,106],[364,108],[392,110],[394,172],[376,188],[356,212],[342,240],[320,242],[304,228],[300,204]]]};
const T2=p=>p.map(([x,y])=>[TX+x,y]);
const J2={jalan:P2.jalan.map(p=>mulus(T2(p),1)),air:mulus(T2(P2.air),1),tajuk:P2.tajuk.map(p=>mulus(T2(p),2)),tebing:P2.tebing.map(p=>mulus(T2(p),1))};
const daunT=(x,y,a,l,k)=>{const u=Math.cos(a),v=Math.sin(a);P([[x-u*l,y-v*l],[x-v*l*.42,y+u*l*.42],[x+u*l,y+v*l],[x+v*l*.42,y-u*l*.42]],k)};
/* tajuk hutan seperti peta lama: isi gelap, rumpun daun di tepi dari terang ke gelap */
function tajukJalur(L,seed,x0,x1){const r=rng(seed);
  for(const p of L){along([...p,p[0]],6,(x,y)=>E(x+(r()-.5)*8,y+(r()-.5)*8,12+r()*5,10+r()*4,'#153a2d'));path(p);c.fillStyle='#16362b';c.fill()}
  for(const p of L){const Lp=[...p,p[0]],a0=p.reduce((s,a,i)=>{const b=p[(i+1)%p.length];return s+a[0]*b[1]-b[0]*a[1]},0)>0?1:-1,G=[];
    along(Lp,1.15,(x,y,a,b)=>{const u=r(),d=-9+u*26,X=x+b*d*a0+(r()-.5)*5,Y=y-a*d*a0+(r()-.5)*5;if(X>x0&&X<x1+20&&Y>-20&&Y<H+20)G.push([u,X,Y])});
    for(const [u,X,Y] of G)if(u>.35)E(X,Y+2,6.5,5.5,'rgba(17,52,44,.55)');
    G.sort((m,n)=>m[0]-n[0]+(r()-.5)*.5);
    for(const [u,X,Y] of G){const t=.1+r()*.25+u*.75;for(let i=0;i<7;i++){const q=r()*6.283,e=Math.sqrt(r())*6,k=t-(Math.sin(q)*e>1?.3:0)+(r()-.5)*.3;daunT(X+Math.cos(q)*e,Y+Math.sin(q)*e*.8,.5+r()*2.1,1.5+r()*1.2,k<.25?'#1b4534':k<.45?'#235a3e':k<.62?'#2f7048':k<.82?'#43914f':k<.97?'#60ad5c':'#92d07c')}}}
  for(let i=0;i<(x1-x0)*.4;i++){const x=x0+r()*(x1-x0),y=r()*H;if(L.some(p=>didalam(p,x,y)))for(let j=0;j<5;j++)daunT(x+(r()-.5)*7,y+(r()-.5)*7,r()*3.14,2,pick(r,['#235a3f','#2f7048','#1f4d38','#43885a']))}}
/* tanah kemah: tepi rumput, isi tanah berbintik, sama seperti tanah() peta lama */
function tanahJalur(L,seed){const r=rng(seed);c.lineJoin='round';
  for(const [k,w] of [['#3f7033',11],['#6f6238',8.4],['#a98a5a',6]])for(const p of L){path(p);c.strokeStyle=k;c.lineWidth=w;c.stroke()}
  for(const p of L){path(p);c.fillStyle='#a98a5a';c.fill()}
  for(const p of L)along([...p,p[0]],2.2,(x,y,a,b)=>{const d=3.2+r()*1.8;for(const s of [1,-1]){const X=x+b*d*s,Y=y-a*d*s;if(!L.some(q=>didalam(q,X,Y)))R(X-1,Y-1,2,2+r()*1.4,pick(r,['#5c9140','#6a9d48','#4c7f38','#7b6b40']))}});
  for(const p of L){const xs=p.map(a=>a[0]),ys=p.map(a=>a[1]),x=Math.min(...xs),y=Math.min(...ys),w=Math.max(...xs)-x,h=Math.max(...ys)-y;
    clip(()=>path(p),()=>{for(let i=0;i<w*h/30;i++)R(x+r()*w,y+r()*h,2+r()*2,1,pick(r,['#b39463','#a08151','#b89a6a','#9a7b4d','#ad8e5e']));
      for(let i=0;i<w*h/550;i++){const X=x+r()*w,Y=y+r()*h;R(X,Y,3+r()*3,1.6,'#8d7046');R(X,Y-.8,2+r()*2,.9,'#c9ad7c')}
      c.globalAlpha=.4;for(let i=0;i<w*h/5000;i++)E(x+r()*w,y+r()*h,5+r()*4,2,'#80764a');c.globalAlpha=1})}}
/* tebing batu bertumpuk dengan rumput menjuntai di bibir atasnya */
function tebingJalur(L,seed){const r=rng(seed);
  for(const p of L){const xs=p.map(a=>a[0]),ys=p.map(a=>a[1]),x0=Math.min(...xs),y0=Math.min(...ys),x1=Math.max(...xs),y1=Math.max(...ys);
    P(p,'#4f3826','#2a1d14',2);
    clip(()=>path(p),()=>{for(let y=y0-6,k=0;y<y1+6;y+=9+r()*4,k++)for(let x=x0-8+(k%2)*5;x<x1+8;){const w=6+r()*8,h=10+r()*8,y2=y+(r()-.5)*5;RR(x,y2,w-1,h,3,pick(r,['#7d5c3c','#8a6945','#6c4f33','#94734c','#765739','#5f452e']),'#33241a',.9);R(x+1.4,y2+1.2,w-3.8,1.5,'rgba(255,228,175,.2)');R(x+1,y2+h-2.2,w-3,1.6,'rgba(28,18,10,.3)');x+=w}
      const g=c.createLinearGradient(0,y0,0,y1);g.addColorStop(0,'rgba(30,20,10,.05)');g.addColorStop(1,'rgba(30,20,10,.35)');R(x0,y0,x1-x0,y1-y0,g)});
    along([...p,p[0]],1.6,(x,y)=>{if(didalam(p,x,y+5)&&!didalam(p,x,y-5)){E(x+(r()-.5)*2,y+1.5+r()*2.5,2.4+r()*2,1.8+r()*1.6,pick(r,['#3f7533','#4f8a3c','#5c9a44','#467f38']));if(r()<.3)R(x,y+3,1,3+r()*4,'#4f8a3c')}})}}
/* air terjun diam (gerak buihnya di airTerjun) */
function terjunJalur(){const r=rng(71),x0=TX+254,x1=TX+303,y0=86,y1=198;
  clip(()=>{c.beginPath();c.rect(x0,y0,x1-x0,y1-y0)},()=>{clip(()=>path(J2.air),()=>{const g=c.createLinearGradient(0,y0,0,y1);g.addColorStop(0,'#4f93b2');g.addColorStop(.6,'#6fb1cb');g.addColorStop(1,'#9fd4e4');R(x0,y0,x1-x0,y1-y0,g);
    for(let i=0;i<120;i++){const x=x0+r()*(x1-x0),y=y0+r()*(y1-y0-14),l=8+r()*26;R(x,y,.8+r()*1.4,l,pick(r,['#d8f1f8','#b4e0ee','#ffffff','#7fbcd3','#3f86a6']))}
    R(x0,y0,x1-x0,2.4,'#e8f8fb');R(x0,y0+2.4,x1-x0,1.6,'#2f6f8c')})});
  for(let i=0;i<90;i++){const a=r()*6.283,d=Math.sqrt(r());E(TX+279+Math.cos(a)*d*30,193+Math.sin(a)*d*8,1.6+r()*2.6,1.2+r()*1.8,pick(r,['#ffffff','#e3f5fa','#c4e8f2','#a9dcea']))}
  for(let i=0;i<26;i++){const y=40+r()*48,x=TX+262+(y-40)*.2+r()*34;R(x,y,3+r()*6,1,pick(r,['#d5eef0','#a9d2db']))}}
/* kotak isometrik: (x,y) sudut depan bawah, u ke kiri-belakang, v ke kanan-belakang, h tinggi */
function isoKotak(x,y,u,v,h,k,K='#2a1810'){const L=[x-2*u,y-u],Rt=[x+2*v,y-v],Bk=[x-2*u+2*v,y-u-v],up=p=>[p[0],p[1]-h];
  P([L,[x,y],up([x,y]),up(L)],k[1],K,1);P([[x,y],Rt,up(Rt),up([x,y])],k[2],K,1);P([up(L),up([x,y]),up(Rt),up(Bk)],k[0],K,1)}
const KAYU=['#b98352','#8a5a33','#6e4528'];
Object.assign(D,{
 /* pondok: atap 1 = beratap rumbia (menutupi orang di dalamnya); j 0 rangka terbuka, 1 rumbia, 2 kabin berdinding */
 pondok(x,y,atap=0,j=0){const a=j==2?46:j==1?45:44,b=j==2?23:j==1?24:21,cy=y-b,h=j==2?45:j==1?33:40,K='#2a1810',r=rng(x+y);
  const L=[x-a,cy],Bk=[x,cy-b],Rt=[x+a,cy],F=[x,y],up=(p,d)=>[p[0],p[1]-d],dn=(p,d)=>[p[0],p[1]+d],at=(p,q,t,d=0)=>[p[0]+(q[0]-p[0])*t,p[1]+(q[1]-p[1])*t-d];
  c.save();c.globalAlpha=polos?0:.32;P([dn(L,5),dn(F,9),[Rt[0]+9,Rt[1]+6],[Bk[0]+12,Bk[1]+8]],'#173f25');c.restore();
  for(const p of [L,F,Rt])B(p[0]-2,p[1]+2,4,8,'#5a3820',K,1);
  P([L,F,dn(F,5),dn(L,5)],'#7a4d2b',K,1.2);P([F,Rt,dn(Rt,5),dn(F,5)],'#5e3a20',K,1.2);
  const dk=[L,Bk,Rt,F];P(dk,'#a2703f',K,1.4);
  clip(()=>path(dk),()=>{for(let i=1;i<11;i++){const t=i/11;Ln([at(L,Bk,t),at(F,Rt,t)],'#7d512d',.9);Ln([at(L,Bk,t+.02),at(F,Rt,t+.02)],'#b9844f',.5)}bintik(L[0],Bk[1],a*2,b*2,a*b*.5,['#b07a47','#8f5f35','#c08d58'],r,2,.7)});
  if(j!=1){const k=j==2?['#7a4c2b','#8f5d35','#5c3a20']:['#6e4729','#80542f','#55361d'];
   P([L,Bk,up(Bk,h),up(L,h)],k[0],K,1.2);P([Bk,Rt,up(Rt,h),up(Bk,h)],k[1],K,1.2);
   for(const [p0,p1] of [[L,Bk],[Bk,Rt]])for(let i=1;i<10;i++){const t=i/10,X=p0[0]+(p1[0]-p0[0])*t,Y=p0[1]+(p1[1]-p0[1])*t;Ln([[X,Y],[X,Y-h]],k[2],.8)}
   const lub=(p0,p1,t0,t1,d0,d1,f)=>{const q=[at(p0,p1,t0,d0),at(p0,p1,t1,d0),at(p0,p1,t1,d1),at(p0,p1,t0,d1)];P(q,f,K,1.2);return q};
   if(j==2){const pt=lub(L,Bk,.22,.5,0,h*.82,'#e0c08a');Ln([at(L,Bk,.5,0),at(L,Bk,.5,h*.82)],K,1.2);
     const w=lub(Bk,Rt,.3,.78,h*.38,h*.82,'#2c5236');clip(()=>path(w),()=>{R(w[0][0],w[0][1]-30,60,60,'rgba(120,170,110,.35)');Ln([at(Bk,Rt,.54,h*.38),at(Bk,Rt,.54,h*.82)],'#6e4529',1.6)});
     isoKotak(x-4,cy-6,5,9,5,['#d6b98a','#a88758','#8f714a']);// bangku
     P([[x-2,cy+6],[x+12,cy-1],[x+24,cy+5],[x+10,cy+12]],'#d8c48c','#8f7a4a',.8);// tikar
     P([[x+10,cy+12],[x+28,cy+3],[x+38,cy+8],[x+20,cy+17]],'#c9a86a','#8f7a4a',.8);
     RR(x+32,cy-12,9,11,2.5,'#7a4d2b',K,1);E(x+36.5,cy-12,4.5,1.8,'#a06e40',K,.8);R(x+32,cy-8,9,1.2,'#3a2a20');// tong
   }else{for(const [p0,p1] of [[L,Bk],[Bk,Rt]]){const o=lub(p0,p1,.18,.82,h*.32,h*.86,'#2f5a3c');clip(()=>path(o),()=>bintik(Math.min(...o.map(a=>a[0])),Math.min(...o.map(a=>a[1])),60,40,90,['#3d7046','#2a5236','#4d8550'],r,2.4,2))}
     for(const [p0,p1] of [[L,Bk],[Bk,Rt]]){Ln([at(p0,p1,.5,h*.32),at(p0,p1,.5,h*.86)],'#8a5a33',2);Ln([at(p0,p1,.18,h*.32),at(p0,p1,.82,h*.32)],'#8a5a33',2.2)}
     E(at(L,Bk,.42,h*.62)[0],at(L,Bk,.42,h*.62)[1],4.6,3.4,'#f1e2b8','#5a3a20',.8);// lampu kecil
     P([[x-22,cy+1],[x+2,cy-11],[x+26,cy+1],[x+2,cy+13]],'#d8c48c','#8f7a4a',.8);P([[x-15,cy+1],[x+2,cy-7.5],[x+19,cy+1],[x+2,cy+9.5]],null,'#c2a86e',.6);isoKotak(x+32,cy+10,4,6,4,KAYU)}
   for(const p of [L,Rt])B(p[0]-2,p[1]-h,4,h,'#8a5a33',K,1);B(Bk[0]-2,Bk[1]-h,4,h,'#74492a',K,1);
   for(const [k,w] of [[K,4.4],['#b07d4a',2.4]])Ln([up(L,h),up(Bk,h),up(Rt,h)],k,w);
   if(j==0){B(F[0]-2,F[1]-22,4,22,'#8a5a33',K,1);Ln([up(L,30),[x-5,cy+7]],K,3.8);Ln([up(L,30),[x-5,cy+7]],'#a87545',2);
     isoKotak(x-26,y+8,6,3,3,KAYU);isoKotak(x+24,y-2,2,7,3,KAYU)}
  }else{// rumbia: tiang di empat sudut, bangku, lalu atap limas
   isoKotak(x-10,cy+4,4,14,5,['#a7764a','#7f5530','#6a4426']);isoKotak(x-30,y+2,6,3,3,KAYU);
   for(const p of [Bk,L,Rt,F])B(p[0]-2,p[1]-h,4,h,'#8a5a33',K,1);
   const A=[x-4,cy-66],EL=[x-53,cy-33],EF=[x+2,cy-5],ER=[x+50,cy-33],EB=[x-4,cy-58];
   const atapK=(p,k,s)=>{P(p,k[0],K,1.4);clip(()=>path(p),()=>{for(let i=0;i<520;i++){let u=r(),v=r();if(u+v>1){u=1-u;v=1-v}const X=p[0][0]+(p[1][0]-p[0][0])*u+(p[2][0]-p[0][0])*v,Y=p[0][1]+(p[1][1]-p[0][1])*u+(p[2][1]-p[0][1])*v,dx=X-A[0],dy=Y-A[1],l=Math.hypot(dx,dy)||1,n=3+r()*5;Ln([[X,Y],[X+dx/l*n,Y+dy/l*n]],pick(r,k),.9)}
     const g=c.createLinearGradient(A[0],A[1],A[0],EF[1]);g.addColorStop(0,'rgba(255,240,190,.12)');g.addColorStop(1,`rgba(60,40,10,${s})`);R(EL[0],A[1],ER[0]-EL[0],EF[1]-A[1],g)})};
   atapK([A,EB,ER],['#9a7432','#a8843f','#b8913f'],.2);atapK([A,EL,EF],['#d9b264','#cfa552','#c49a45','#e6c578','#b88d3c'],.16);atapK([A,EF,ER],['#c49a45','#b58836','#cfa552','#a07a33'],.32);
   for(const [p0,p1] of [[EL,EF],[EF,ER]])for(let t=0;t<=1;t+=.03){const X=p0[0]+(p1[0]-p0[0])*t,Y=p0[1]+(p1[1]-p0[1])*t;Ln([[X,Y-1],[X+(r()-.5)*1.5,Y+2+r()*3]],pick(r,['#8f6c2e','#b8913f','#d6b36a']),1)}
   Ln([A,EF],'#8f6c2e',1.4)}},
 dermaga(x,y){const q=(a,b)=>[TX+a,b],K='#2a1810',tg=(a,b,h,air)=>{if(air&&!polos)E(TX+a,b+1,3.6,1.4,'rgba(220,245,250,.55)');B(TX+a-2,b-h,4.4,h,'#6e4429',K,1);R(TX+a-1.4,b-h,1.2,h,'#9a673d');E(TX+a+.2,b-h,2.4,1.2,'#b98352',K,.7)};
  tg(213,266,12);tg(196,277,13);tg(176,288,13);
  const A0=[157,296],A1=[213,265],B0=[186,314],B1=[243,282];
  P([q(...A0),q(...B0),q(B0[0],B0[1]+4),q(A0[0],A0[1]+4)],'#5e3a1f',K,1);P([q(...B0),q(...B1),q(B1[0],B1[1]+4),q(B0[0],B0[1]+4)],'#4a2c18',K,1);
  const dk=[q(...A0),q(...A1),q(...B1),q(...B0)];P(dk,'#8d5c31',K,1.4);
  clip(()=>path(dk),()=>{for(let i=1;i<13;i++){const t=i/13,a=[A0[0]+(A1[0]-A0[0])*t,A0[1]+(A1[1]-A0[1])*t],b=[B0[0]+(B1[0]-B0[0])*t,B0[1]+(B1[1]-B0[1])*t];Ln([q(...a),q(...b)],'#5a3519',1);Ln([q(a[0]+1.3,a[1]-.5),q(b[0]+1.3,b[1]-.5)],'#ae7a44',.7)}});
  tg(158,300,14);tg(240,298,22,1);tg(220,307,22,1);tg(200,318,20,1)},
 bongkah(x,y,w=24,air=0){const h=w*.56,r=rng(x*7+y),K='#33383a';if(air&&!polos){Ln([[x-w*.62,y-1],[x-w*.2,y+2.2],[x+w*.3,y+2],[x+w*.62,y-1]],'rgba(215,240,248,.75)',1.3)}else E(x+2,y,w*.58,w*.16,'rgba(20,45,40,.35)');
  const p=[[x-w*.5,y-h*.18],[x-w*.47,y-h*.62],[x-w*.3,y-h*.95],[x+w*.05,y-h],[x+w*.36,y-h*.9],[x+w*.5,y-h*.55],[x+w*.46,y-h*.12],[x+w*.2,y],[x-w*.25,y]];P(p,'#8c8676',K,1.3);
  clip(()=>path(p),()=>{P([[x-w*.44,y-h*.6],[x-w*.28,y-h*.92],[x+w*.05,y-h*.97],[x+w*.34,y-h*.86],[x+w*.4,y-h*.55],[x,y-h*.42]],'#b4ad98');P([[x-w*.2,y-h*.8],[x+w*.12,y-h*.88],[x+w*.2,y-h*.72],[x-w*.05,y-h*.66]],'#cdc7b2');R(x-w*.5,y-h*.25,w,h*.3,'rgba(40,45,45,.28)');for(let i=0;i<w*.6;i++)R(x+(r()-.5)*w*.8,y-h*.2-r()*h*.7,1.2,1,pick(r,['#a29b86','#7d7869','#c2bca8']))})},
 lentera(x,y,h=20){const K='#24160f';if(!polos)R(x-3,y-1,7,2.5,'rgba(20,40,25,.35)');B(x-1,y-h,2,h,'#5a3820',K,.8);RR(x-3.5,y-h-8,7,8,1.5,'#3a2a1c',K,1);R(x-2.3,y-h-6.6,4.6,5,'#ffd98a');R(x-2.3,y-h-6.6,4.6,1.4,'#fff3c4');P([[x-4.5,y-h-8],[x,y-h-12],[x+4.5,y-h-8]],'#2a1d14')},
 ilalang(x,y){const r=rng(x*3+y);for(let i=0;i<7;i++){const a=x+(r()-.5)*8;Ln([[a,y],[a+(r()-.5)*5,y-6-r()*7]],pick(r,['#3b7434','#79ad52','#2f6636','#5d9a45']),1)}}
});
function dasar2(){rumputJalur(L1+W-1,WB-L1-W+1,57);{const r=rng(58);c.save();c.lineJoin='round';for(const p of J2.tajuk)for(let w=150;w>20;w-=10){path(p);c.strokeStyle='rgba(16,62,58,.08)';c.lineWidth=w;c.stroke()}c.restore();
    for(let i=0;i<70;i++)E(TX+r()*L2,r()*H,10+r()*26,5+r()*12,pick(r,['rgba(38,86,44,.22)','rgba(30,74,40,.2)','rgba(110,160,70,.12)']))}tanahJalur(J2.jalan,59);tebingJalur(J2.tebing,63);genang(J2.air,61,1);{const r=rng(62);clip(()=>path(J2.air),()=>{R(TX+140,30,220,320,'rgba(90,170,175,.22)');for(let i=0;i<160;i++){const x=TX+150+r()*200,y=200+r()*140,e=2+r()*5;E(x,y,e,e*.6,pick(r,['rgba(120,165,160,.35)','rgba(70,120,130,.35)','rgba(160,200,195,.25)']))}})}terjunJalur()}
/* batang pohon di bawah tajuk, tajuk hutan jalur kanan, lalu tepi hutan lama yang menyambung ke jalur kanan */
const HUTAN2=[[6,92,50,16],[48,104,50,17],[88,122,50,16],[140,126,48,16],[232,76,44,15],[352,104,46,16],[388,292,50,17],[410,304,50,16]].map(([x,y,h,w])=>['hutan',TX+x,y,h,w,0]);
function tepi2(){
  for(const a of HUTAN2)D.hutan(...a.slice(1));
  const r=rng(99),x0=L1+W-2,e=y=>{for(const l of KORIDOR){const d=Math.abs(y-l[l.length-1][1]);if(d<36)return Math.max(0,(d-22)/14)*22}if(y>222&&y<366)return 2;return 18+Math.sin(y*.045)*7+Math.sin(y*.13+1)*4+Math.sin(y*.29+2)*2},p=[];
  for(let y=-40;y<=H+40;y+=3)p.push([x0+e(y),y]);for(let y=H+40;y>=-40;y-=4)p.push([y>258&&y<366?x0-1:x0-60,y]);
  {const g=c.createLinearGradient(x0-40,0,x0+70,0);g.addColorStop(0,'rgba(8,18,24,0)');g.addColorStop(.4,'rgba(8,18,24,.22)');g.addColorStop(1,'rgba(8,18,24,0)');R(x0-40,0,110,H,g)}
  tajukJalur([...J2.tajuk,p],77,L1+W,WB)}
/* koordinat di bawah = piksel peta (setengah piksel ilustrasi 2x); jalur kanan ditambah TX */
const KAFE=[68,71,195,151],GYM=[68,271,188,134],SAS=[68,450,171,137],API2=[TX+95,316];
const PONDOK=[[TX+191,438,0],[TX+322,400,1],[TX+290,546,0]],AIR={x:TX+258,w:38,y0:80,y1:192};
const LENTERA=[[TX+84,236],[TX+371,420]],BOHLAM2=bohlam(TX+30,246,TX+68,224,5);
const T=(k,g,p,x,y,dir,st,ax=x,ay=y+10)=>{const [a,b]=dekatJalan(ax,ay);return [k,g,p,x,y,a,b,dir,st]};
/* ---------- jalur 0, paling kiri: minimarket, salon, barbershop. Ditulis dalam koordinat jalur (0..L0); di dunia lama letaknya x-L0 ---------- */
const L0=468,U=x=>x-L0;
const KEBUN0=[[[-9,-9],[428,-9],[428,92],[308,92],[308,234],[236,234],[236,222],[182,222],[182,234],[-9,234]],
  [[333,130],[428,130],[428,234],[305,234],[305,172],[333,172]],
  [[-9,276],[316,276],[316,422],[176,422],[176,402],[138,402],[138,448],[-9,448]],
  [[-9,448],[300,448],[300,520],[272,520],[272,560],[428,560],[428,649],[-9,649]],
  [[355,282],[428,282],[428,312],[355,312]],[[357,350],[428,350],[428,506],[357,506]]];
/* sel yang boleh dilewati di jalur 0: paving, teras, lantai toko lewat pintunya */
const JALAN0=[[428,-9,49,660],[308,92,120,38],[-9,234,437,42],[182,215,54,20],[300,276,52,284],[352,312,76,38],[138,402,38,46],[138,418,214,30],[272,520,156,40],
  
  [131,104,158,8],[131,104,15,50],[161,104,15,50],[232,104,22,50],[130,146,124,8],[190,146,40,70],
  [86,356,150,20],[140,356,36,48],[112,536,150,14],[196,512,66,38],[258,522,16,30]];
const lewat0=(x,y)=>JALAN0.some(([a,b,w,h])=>x>=a&&x<a+w&&y>=b&&y<b+h)?1:0;
function kebun0(){const r=rng(171);for(const p of KEBUN0){c.lineJoin='miter';path(p);c.strokeStyle='#5c5d52';c.lineWidth=2;c.stroke();c.fillStyle='#558a39';c.fill();
  clip(()=>path(p),()=>{const xs=p.map(a=>a[0]),ys=p.map(a=>a[1]),x=Math.min(...xs),y=Math.min(...ys),w=Math.max(...xs)-x,h=Math.max(...ys)-y;bintik(x,y,w,h,w*h/6,['#4c7f34','#649a43','#70a64c'],r);path(p);c.strokeStyle='#4a5c35';c.lineWidth=8;c.stroke();c.strokeStyle='#bcb8ab';c.lineWidth=6;c.stroke()})}
  // tanah berpasir di depan pintu barbershop
  const g=c.createRadialGradient(232,600,2,232,600,24);g.addColorStop(0,'#d8c08a');g.addColorStop(.7,'rgba(210,186,130,.8)');g.addColorStop(1,'rgba(200,176,120,0)');c.fillStyle=g;c.beginPath();c.ellipse(232,600,26,14,0,0,7);c.fill()}
const PRODUK=['#d9534a','#e9b13c','#4f86c6','#5fae5a','#f2f2f2','#e07a3a','#8a5ac0','#c94a6a'];
function rakToko(x,y,w,h,n,r){B(x,y,w,h,'#9aa3ad',TG);R(x+1.5,y+1.5,w-3,h-3,'#5f6874');const q=(h-3)/n;for(let j=0;j<n;j++){const b=y+1.5+j*q;R(x+1.5,b+q-1.4,w-3,1.4,'#c9d0d8');for(let a=x+2.5;a<x+w-3;a+=2.6)R(a,b+q-1.4-(2.4+r()*1.6),2,2.4+r()*1.6,pick(r,PRODUK))}R(x+1.5,y+1.5,w-3,1,'rgba(255,255,255,.3)')}
function kulkas(x,y,w,h,n,r){B(x,y,w,h,'#2e3540',TG);const q=(w-2)/n;for(let i=0;i<n;i++){const a=x+1+i*q;R(a+.6,y+2,q-1.2,h-4,'#9fc6d6');for(let j=0;j<5;j++)for(let k=0;k<3;k++)R(a+1.5+k*(q-3)/3,y+4+j*(h-8)/5,(q-4)/3-.4,(h-8)/5-1.4,pick(r,['#e05a4a','#f2f2f2','#4a8ad0','#7ac06a','#f0c84a']));R(a+.6,y+2,1.2,h-4,'rgba(255,255,255,.45)')}}
function belang(x,y,w,t=1){for(const [k,d] of [['#c8463a',0],['#f0f0ea',3*t],['#e2b33c',4.6*t],['#f0f0ea',7.6*t],['#3f63a8',9.2*t]])R(x,y+d,w,2.6*t,k)}
function minimarket(){const [x,y,w,h]=[110,47,198,110],r=rng(201);
  R(x,y,w,h+5,TG);R(x+2,y+2,w-4,h,'#f2efe6');belang(x+4,y+5,w-8);
  ubin(x+6,y+24,w-12,h-26,10.5,['#e4e8ec','#dfe4e9','#e8ecef','#dce1e6'],'#c3cad2');
  rakToko(131,69,42,34,3,r);rakToko(178,71,52,38,3,r);B(236,84,13,22,'#c8463a',TG,.9);for(let j=0;j<3;j++)R(238,87+j*6,9,4,pick(r,PRODUK));
  kulkas(250,71,32,38,2,r);B(285,82,12,26,'#3a4250',TG);R(287,85,8,6,'#e8a33a');R(287,94,8,10,'#5a6470');
  kulkas(116,92,12,55,1,r);rakToko(147,110,12,36,4,r);rakToko(178,113,52,32,3,r);
  // kasir dan ATM
  B(255,114,18,36,'#c79a5a',TG);R(255,114,18,3,'#e1b878');B(259,117,10,8,'#30353e',TG,.8);R(260,118,8,4,'#7dc4d8');B(258,135,8,6,'#5a616d',TG,.7);
  B(289,122,12,24,'#2f6a5a',TG);R(291,125,8,7,'#8fd0c0');for(let i=0;i<3;i++)R(291+i*3,135,2,2,'#e8ecef');
  // kanopi belang, papan nama polos, kaca depan dan pintu dorong
  R(x-2,157,w+4,15,'#f0f0ea');belang(x-2,159,w+4,1.1);B(184,157,50,16,'#fafaf6',TG);
  R(x+2,172,w-4,43,'#d8cfbd');for(let b=172;b<215;b+=4)for(let a=x+2+(b/4%2)*3;a<x+w-2;a+=6)R(a,b,5.4,3.4,pick(r,['#e3dccb','#d9d1bf','#e8e1d1']));
  kaca(125,178,52,32,2);kaca(242,178,52,32,2);for(const a of [125,242]){R(a+2,203,48,2,'#c8463a');R(a+2,205,48,2,'#e2b33c')}
  B(182,176,52,39,'#6f7f8c',TG);kaca(184,178,48,37,2);R(207,180,2,33,'#4a5a66');R(204,195,1.4,6,'#cfd6dc');R(210.6,195,1.4,6,'#cfd6dc');
  B(193,215,30,7,'#4a4f58',TG,.8);for(let i=0;i<6;i++)R(195+i*5,216.5,3,4,'#3a3f48');
  // tempat sampah samping
  for(const b of [112,136]){B(96,b,12,22,'#5c636e',TG);R(97.5,b+1.5,9,3,'#7a828e');R(97.5,b+8,9,1,'#454b55')}}
function kursiSalon(x,y){E(x,y+9,6,2.4,'rgba(30,30,40,.3)');R(x-1,y+3,2,6,'#7d858f');E(x,y+9,5,1.8,'#5a616d','#22252b',.8);RR(x-7,y-12,14,10,3,'#22252b','#111318',1);RR(x-6,y-3,12,7,2,'#30343c','#111318',1);R(x-8,y-6,2,8,'#30343c');R(x+6,y-6,2,8,'#30343c');R(x-5,y-11,10,2,'rgba(255,255,255,.12)')}
function cermin(x,y,w,h,k='#a8743f'){B(x,y,w,h,k,TG);const g=c.createLinearGradient(x,y,x+w,y+h);g.addColorStop(0,'#b9dbe6');g.addColorStop(1,'#7fb0c4');R(x+1.6,y+1.6,w-3.2,h-3.2,g);Ln([[x+3,y+h-4],[x+w-5,y+3]],'rgba(255,255,255,.55)',1.4)}
function botol(x,y,r){for(let i=0;i<4;i++)R(x+i*3.4,y-4-r()*2,2.4,4+r()*2,pick(r,['#e07aa0','#7ab0e0','#f0c84a','#f2f2f2','#7ac06a']))}
function lantaiKayu(x,y,w,h){const r=rng(x+y);clip(()=>{c.beginPath();c.rect(x,y,w,h)},()=>{for(let b=y,k=0;b<y+h;b+=4.2,k++)for(let a=x-(k%3)*7,l;a<x+w;a+=l){l=16+r()*10;R(a,b,l-.7,3.6,pick(r,['#9a6234','#a46a3a','#8e5a2e','#a8703f']));R(a,b,l-.7,.7,'rgba(255,230,190,.18)')}
  const g=c.createLinearGradient(0,y,0,y+8);g.addColorStop(0,'rgba(40,25,15,.45)');g.addColorStop(1,'rgba(40,25,15,0)');R(x,y,w,8,g)})}
function bata(x,y,w,h,k,nat){const r=rng(x*7+y);B(x,y,w,h,nat,TG);clip(()=>{c.beginPath();c.rect(x+1,y+1,w-2,h-2)},()=>{for(let b=y+1,j=0;b<y+h;b+=4,j++)for(let a=x+1-(j%2)*4;a<x+w;a+=8)R(a,b,7.2,3.3,pick(r,k))});R(x,y,w,2,'rgba(255,255,255,.25)')}
function salon(){const [x,y,w,h]=[64,288,192,114],r=rng(211);
  R(x,y,w,h,TG);R(x+2,y+2,w-4,h-4,TB);R(x+4,y+4,w-8,28,'#efe6d6');R(x+4,y+30,w-8,2,'#cdbf9f');ubin(x+4,y+32,w-8,h-48,12,['#e6dccb','#e0d6c4','#eae1d1','#ddd2bf'],'#c4b89f');
  B(81,296,9,11,'#a8743f',TG,.8);R(82.5,297.5,6,8,'#d98a8a');cermin(97,293,17,20);cermin(136,293,17,20);E(125,303,3,2.6,'#ffe9a8','#6a5a3a',.8);Ln([[125,292],[125,300]],'#4a4a48',.8);
  for(const a of [91,131])B(a,313,30,8,'#8a5a33',TG);botol(108,313,r);botol(148,313,r);B(168,316,12,20,'#2f343c',TG,.8);for(let j=0;j<3;j++)R(170,319+j*6,8,1.2,'#7d858f');botol(170,317,r);
  B(193,309,26,4,'#8a5a33',TG,.8);botol(196,309,r);B(214,292,32,14,'#9a6234',TG);R(229,293,1,12,'#6a4128');R(226,298,2,2,'#e1b878');R(232,298,2,2,'#e1b878');
  // dua wastafel keramas dengan kursi
  for(const a of [197,225]){E(a,326,9,6,'#f4f4f4','#5a616d',1);E(a,325.5,5.4,3.4,'#cfd6dc');kursiSalon(a,348)}B(211,333,5,14,'#3a3f48',TG,.7);
  kursiSalon(107,345);kursiSalon(147,345);
  // sofa tunggu, bangku depan, tanaman
  RR(68,334,15,34,3,'#c9b89a',TG,1);R(70,336,5,30,'#b3a282');B(87,376,38,10,'#8a5a33',TG);R(87,376,38,2,'#b07a45');B(190,376,40,10,'#8a5a33',TG);R(190,376,40,2,'#b07a45');
  D.pot(78,322,'b','#c98a55');D.pot(78,388,'b','#c98a55');D.pot(130,390,'b','#e9e5db');D.pot(177,390,'b','#e9e5db');D.pot(240,388,'b','#c98a55');
  // dinding depan bata rendah dengan pintu tengah
  for(const [a,b] of [[x,140],[176,x+w]])bata(a,388,b-a,14,['#c9b79a','#d4c3a6','#bfac8e','#cdbc9f'],'#8f7f66')}
function barber(){const [x,y,w,h]=[96,466,176,124],r=rng(221);
  R(x,y,w,h,TG);R(x+2,y+2,w-4,h-4,TB);R(x+4,y+4,w-8,28,'#efe6d6');R(x+4,y+30,w-8,3,'#6a4128');lantaiKayu(x+4,y+33,w-8,h-58);
  B(103,478,10,11,'#8a5a33',TG,.8);R(104.5,479.5,7,8,'#f0ead8');cermin(118,470,20,23,'#6a4128');cermin(160,470,20,23,'#6a4128');
  for(const a of [142,184]){B(a,482,16,3,'#6a4128',TG,.7);botol(a+1,482,r)}B(211,480,24,11,'#6a4128',TG,.8);R(213,482,20,7,'#8fb0c8');R(213,486,20,3,'#6a8a5a');B(239,478,9,12,'#f4f0e6',TG,.7);for(let j=0;j<3;j++)R(240.5,481+j*3,6,.8,'#8a8a8a');
  // meja cukur panjang dengan laci, alat, kursi
  B(112,494,84,13,'#7b4b2c',TG);R(112,494,84,3,'#a46a3e');B(146,498,14,8,'#6a4128',TG,.7);R(152,501,3,1.2,'#e1b878');for(const a of [120,134,166,182])RR(a,491,3,4,1,pick(r,['#3f6fb5','#c94040','#30353e']),TG,.6);
  kursiSalon(130,525);kursiSalon(172,525);
  B(199,495,9,13,'#7d858f',TG);R(200.5,496.5,6,2,'#9aa2ac');RR(211,494,40,18,3,'#cbbd9f',TG,1);R(213,496,36,6,'#b8a985');for(const a of [218,231,244])R(a-5,503,11,7,'#d8cbad');
  Ln([[258,492],[258,516]],'#6a4128',1.6);Ln([[254,494],[262,494]],'#6a4128',1.4);E(258,517,4,1.5,'#6a4128');
  // samping kiri: meja dengan dispenser air
  B(99,512,12,34,'#7b4b2c',TG);RR(101,515,8,12,2,'#bcd8e6',TG,.8);B(101,532,8,8,'#e8ecef',TG,.7);
  // kursi tunggu, tanaman, gantungan jaket
  for(const a of [126,160])B(a,552,16,8,'#5a3a24',TG);D.pot(195,560,'b','#e9e5db');Ln([[247,537],[247,560]],'#3a3f48',1.6);RR(243,540,8,12,2,'#2f3440');
  // dinding depan bata merah dengan pintu, pintu kaca samping
  for(const [a,b] of [[x,208],[238,x+w]])bata(a,566,b-a,24,['#9a4a30','#a85238','#8e4229','#b05a3e'],'#5a2a1a');
  R(268,520,4,30,'#9fc6d6');R(268,520,1.2,30,'#e6f5f5')}
const D0={
 tiangCukur(x,y){B(x-4,y-24,8,22,'#e8ecef',TG);clip(()=>{c.beginPath();c.rect(x-3,y-22,6,18)},()=>{for(let i=-4;i<8;i++){c.fillStyle=i%2?'#c8463a':'#3f63a8';c.beginPath();c.moveTo(x-3,y-22+i*5);c.lineTo(x+3,y-26+i*5);c.lineTo(x+3,y-24+i*5);c.lineTo(x-3,y-20+i*5);c.fill()}});R(x-3,y-22,1.4,18,'rgba(255,255,255,.35)');B(x-5,y-27,10,4,'#9aa2ac',TG,.8);B(x-5,y-4,10,4,'#9aa2ac',TG,.8)},
 rakSepeda(x,y,w=32){R(x-1,y-1,w+2,3,'rgba(30,35,30,.3)');B(x,y-2,w,2,'#3a3f48','#15181d',.6);for(let a=x+3;a<x+w-1;a+=6){c.strokeStyle='#15181d';c.lineWidth=2.4;c.beginPath();c.moveTo(a,y);c.lineTo(a,y-11);c.arc(a+2,y-11,2,Math.PI,0);c.lineTo(a+4,y);c.stroke();c.strokeStyle='#5d6672';c.lineWidth=1.2;c.stroke()}},
 pot0(x,y,w,h){bata(x,y,w,h,['#8a5a33','#7b4b2c','#94633a'],'#4a2e1a');R(x+2,y+2,w-4,h-4,'#5a3a24');const r=rng(x*3+y),n=Math.max(2,Math.round(w*h/60));for(let i=0;i<n;i++)rimbun(x+3+r()*(w-6),y+3+r()*(h-6),3.4,3,x+i);for(let i=0;i<n*2;i++)R(x+3+r()*(w-6),y+3+r()*(h-6),1.8,1.8,pick(r,['#ffffff','#ffd04a','#f08aa0','#e86a5a']))},
 kotakKoran(x,y){B(x-5,y-20,10,20,'#7b4b2c',TG);R(x-3,y-18,6,5,'#a46a3e');R(x-3,y-10,6,1.2,'#5a3a24')},
 tongBulat(x,y){E(x,y-1,5,2,'rgba(30,35,30,.3)');RR(x-4.5,y-12,9,12,2,'#6c737e',TG,1);E(x,y-12,4.5,1.8,'#4a515b','#2a2e36',.6);for(let i=0;i<3;i++)R(x-3+i*2.6,y-9,1,7,'#5a616c')}};
Object.assign(D,D0);
function dasar0(){c.save();c.translate(-L0,0);paving([[-9,-9,L0+18,H+18]],-9,L0+9,191);kebun0();minimarket();salon();barber();c.restore()}
/* benda di jalur 0, koordinat jalur; dipindah ke dunia lewat geser0 */
const BARU0=[
 ...[[18,40],[76,44],[132,28],[190,28],[246,30],[292,28],[346,42],[396,68],[40,86],[16,134],[60,156],[38,190],[18,326],[45,394],[38,500],[24,580],[60,652],[112,656],[176,654],[238,652],[300,640],[362,644],[396,618],[393,402],[393,500]].map(([x,y],i)=>['pohon',x,y,60+(i*7)%10,44+(i*5)%8]),
 ['pagar',0,232,[[-9,212,112,20]]],['pagar',405,234,[[405,146,16,86]]],['pagar',358,150,[[358,133,48,16]]],['pagar',0,440,[[-9,418,88,20]]],
 ['perdu',102,430,16,15],['perdu',124,430,16,15],['perdu',192,432,18,16],['perdu',80,612,18,15],['perdu',200,616,20,16],['perdu',270,620,18,15],
 ...[[420,90],[420,150],[302,308],[362,308],[302,522],[362,520]].map(([x,y])=>['lampu',x,y]),
 ['bangku',372,212],['bangkuS',300,378],['sepeda',328,158],['sepeda',328,176,'#50607f'],
 ['rakSepeda',258,214,32],['rakSepeda',342,304,46],['rakSepeda',206,430,30],['pot',412,306,'b','#c98a55'],['kotakKoran',310,200],['tongBulat',117,232],['tiangCukur',280,514],
 ['pot0',338,70,49,18],['pot0',263,300,17,40],['pot0',263,358,17,40],['pot0',366,565,50,20]];
const geser0=a=>a[0]=='pagar'?['pagar',U(a[1]),a[2],a[3].map(([x,y,w,h])=>[U(x),y,w,h])]:[a[0],U(a[1]),...a.slice(2)];
/* tempat orang di jalur 0: belanja, salon, barbershop */
const T0=(k,g,x,y,dir,st,ax=x,ay=y+10)=>T(k,g,1,U(x),y,dir,st,U(ax),ay);
const TEMPAT0=[T0('toko','t0',140,110,'u',1,140,110),T0('toko','t1',204,110,'u',1,204,110),T0('toko','t2',244,110,'u',1,244,110),T0('toko','t3',134,128,'l',1),T0('toko','t4',247,138,'r',1),T0('toko','t5',170,128,'r',1),
 T0('salon','s0',107,345,'u',1,107,362),T0('salon','s1',147,345,'u',1,147,362),T0('salon','s2',197,346,'u',1,197,364),T0('salon','s3',225,346,'u',1,225,364),T0('salon','s4',76,352,'r',0,90,352),
 T0('cukur','c0',130,523,'u',1,130,540),T0('cukur','c1',172,523,'u',1,172,540),T0('cukur','c2',222,510,'d',0,222,530),T0('cukur','c3',240,510,'d',0,240,530)];
/* lampu toko dan salon untuk lapisan cahaya, koordinat jalur */
function cahaya0(x){for(const [a,b,r,k,q] of [[160,95,40,'235,245,255',.34],[230,95,40,'235,245,255',.34],[200,130,46,'235,245,255',.3],[208,190,30,'235,245,255',.26],[125,303,20,'255,215,150',.4],[110,330,30,'255,225,170',.26],[200,335,34,'255,225,170',.24],[150,505,34,'255,205,140',.3],[230,505,26,'255,205,140',.24]])sinarB(x,U(a),b,r,k,q)}
/* ---------- jalur 3, paling kanan: hutan dengan rumah pohon dan gedung Kopdes. Koordinat jalur 0..L3; di dunia lama x+WB. Digambar isometrik seperti pondok di pool 2 ---------- */
const L3=500,WR=WB+L3,V3=x=>WB+x;
const iso=(ox,oy)=>(a,b,z=0)=>[ox+2*a+2*b,oy+a-b-z];
const PQ=(S,l,f,s,w=1)=>P(l.map(q=>S(...q)),f,s,w);
/* jalan setapak dari dekat pondok pool 2, tangga rumah pohon, dek, dan pelataran Kopdes; koordinat jalur 3 */
const JALAN3=[[[-96,472],[-40,468],[20,446],[70,410],[130,372],[200,350],[258,336]],[[20,446],[70,470],[112,484]],[[258,336],[214,290],[174,248]]];
/* dek berbentuk L di depan dan kanan pondok, menghindari batang pohon; titik iso (a,b) di ketinggian dek */
const DEK3=[[68,206],[156,250],[220,218],[208,212],[162,231],[90,195]];
const PELATARAN3=[[130,469],[322,565],[276,588],[82,494]];
const lewat3=(x,y)=>JALAN3.some(l=>dekatGaris(l,x,y)<9)||didalam(DEK3,x,y)||didalam(PELATARAN3,x,y)?1:0;
const TAJUK3=[[[-22,-40],[24,-40],[20,40],[28,140],[16,240],[26,330],[14,400],[-22,410]],[[-22,505],[18,505],[26,580],[14,690],[-22,690]],
  [[-20,-40],[L3+40,-40],[L3+40,24],[430,30],[360,18],[300,34],[240,14],[160,26],[100,12],[40,30],[-20,20]],[[L3-34,-40],[L3+40,-40],[L3+40,690],[L3-40,690],[L3-26,600],[L3-44,520],[L3-30,420],[L3-48,330],[L3-30,240],[L3-46,150],[L3-28,60]],
  [[-20,624],[120,612],[200,628],[290,616],[380,630],[L3+40,620],[L3+40,690],[-20,690]]].map(p=>p.map(([x,y])=>[V3(x),y]));
function dasar3(){clip(()=>{c.beginPath();c.rect(WB,0,L3,H)},()=>{rumputJalur(WB,L3,301);const r=rng(302);for(let i=0;i<90;i++){const x=V3(r()*L3),y=r()*H;E(x,y,8+r()*16,4+r()*7,pick(r,['rgba(20,50,30,.22)','rgba(90,140,60,.18)','rgba(30,60,40,.2)']))}});
  jalanTanah(JALAN3.slice(0,2).map((l,i)=>[l.map(([x,y])=>[V3(x),y]),i?9:11,303+i]));
  tajukJalur(TAJUK3,305,WB-120,WR);
  {const r=rng(306);for(let y=-10;y<680;y+=26){if(y>396&&y<516)continue;const n=r()<.45?2:1;for(let k=0;k<n;k++){const x=WB-34+r()*50+k*12,q=13+r()*10;rimbun(x,y+r()*12,q,q*.82,307+y*3+k)}}
   for(const [x,y,q] of [[-30,392,18],[6,388,16],[-34,528,18],[10,524,15]])rimbun(V3(x),y,q,q*.82,310+x)}
  /* jalan menanjak: anak tangga kayu melintang di tanjakan dari pool 2 */
  {const st=[[-100,473],[-40,468],[20,446],[52,423]].map(([x,y])=>[V3(x),y]);let n=0;along(st,9,(x,y,a,b)=>{if(n++%1)return;const w=7.5;Ln([[x+b*w,y-a*w+1.4],[x-b*w,y+a*w+1.4]],'rgba(40,26,14,.55)',2.4);Ln([[x+b*w,y-a*w],[x-b*w,y+a*w]],'#6a4426',2);Ln([[x+b*w,y-a*w-.7],[x-b*w,y+a*w-.7]],'#9a6a3e',.7)})}}
/* gedung Kopdes Merah Putih: atap seng merah, kanopi, etalase, pintu gudang merah dengan ramp. (x,y) = sudut depan paling bawah */
function kopdes(x,y){const A=88,Bd=44,Hd=46,Rf=16,o=4,S=iso(x-2*A,y-A),r=rng(x+y),Q=(l,f,s,w)=>PQ(S,l,f,s,w),K='#3a3f48';
  // pelataran paving abu
  Q([[-12,-36],[100,-36],[100,48],[-12,48]],'#8f9196','#4a4c52',1.4);
  for(let a=-12;a<=100;a+=6)Ln([S(a,-36),S(a,48)],'rgba(40,42,48,.18)',.6);for(let b=-36;b<=48;b+=6)Ln([S(-12,b),S(100,b)],'rgba(40,42,48,.18)',.6);
  Q([[-12,-36],[100,-36],[100,-34],[-12,-34]],'#6c6e74');Q([[88,0],[96,0],[96,44],[88,44]],'rgba(20,22,30,.22)');
  // dinding samping kanan
  Q([[A,0,0],[A,Bd,0],[A,Bd,Hd],[A,0,Hd]],'#c6cad3',K,1);Q([[A,0,Hd],[A,Bd,Hd],[A,Bd/2,Hd+Rf]],'#d0d4dc',K,1);
  for(const b of [0,15,29,42])Q([[A,b,0],[A,b+2,0],[A,b+2,Hd],[A,b,Hd]],'#eef0f4','#9aa0aa',.6);
  for(const [b0,b1] of [[2,15],[17,29],[31,42]]){Q([[A,b0+1,35],[A,b1-1,35],[A,b1-1,42],[A,b0+1,42]],'#2a3140','#1b1f28',.6);for(let b=b0+3;b<b1-1;b+=3)Ln([S(A,b,35),S(A,b,42)],'#4a5466',.6)}
  // dinding depan
  Q([[0,0,0],[A,0,0],[A,0,Hd],[0,0,Hd]],'#e6e8ed',K,1.2);Ln([S(0,0,24),S(A,0,24)],'#b9bec8',.8);
  for(const [a0,a1] of [[2,14],[16,28],[30,42],[44,56],[58,66],[68,86]]){Q([[a0+1,0,35],[a1-1,0,35],[a1-1,0,42],[a0+1,0,42]],'#2a3140','#1b1f28',.6);for(let a=a0+3;a<a1-1;a+=3)Ln([S(a,0,35),S(a,0,42)],'#4a5466',.6)}
  // etalase kaca dan pintu kaca, diapit panel merah bergaris
  const kacaIso=(a0,a1,z1,k1,k2)=>{Q([[a0,0,1],[a1,0,1],[a1,0,z1],[a0,0,z1]],k1,'#2c3546',1);for(let a=a0+2;a<a1;a+=4)Ln([S(a,0,2),S(a,0,z1-1)],'#4a5a6e',.6);Ln([S(a0+1.5,0,z1-4),S(a0+4,0,z1-1)],k2,1.2)};
  kacaIso(4,11,20,'#d8cc9e','#f4ecd0');Ln([S(7.3,0,8),S(7.3,0,11)],'#4a4030',.8);Ln([S(7.9,0,8),S(7.9,0,11)],'#4a4030',.8);
  for(const a of [18,32,46])kacaIso(a,a+8,20,'#7fa6b8','#d6eef4');
  for(const a of [1.5,11.5,15.5,26.5,29.5,40.5,43.5,54.5]){Q([[a,0,0],[a+2.2,0,0],[a+2.2,0,22],[a,0,22]],'#c0392b','#7a1f18',.6);Ln([S(a+1.1,0,1),S(a+1.1,0,21)],'#e05a4a',.5)}
  for(const a of [0,14,28,42,56,66,86])Q([[a,0,0],[a+2,0,0],[a+2,0,Hd],[a,0,Hd]],'#f4f5f8','#9aa0aa',.6);
  // pintu gudang merah dan ramp
  Q([[68,0,0],[86,0,0],[86,0,22],[68,0,22]],'#c0392b','#5a1a14',1);for(let a=69.5;a<86;a+=1.6)Ln([S(a,0,.5),S(a,0,21.5)],'#9e2c22',.5);Ln([S(77,0,0),S(77,0,22)],'#5a1a14',.8);Ln([S(76.3,0,9),S(76.3,0,12)],'#e8e8e8',.7);Ln([S(77.8,0,9),S(77.8,0,12)],'#e8e8e8',.7);
  Q([[67,0,1.5],[87,0,1.5],[87,-14,0],[67,-14,0]],'#b4b6ba','#6c6e74',1);Q([[87,0,1.5],[87,-14,0],[87,0,0]],'#8a8c91');
  // tangga depan toko
  Q([[-2,0,3],[57,0,3],[57,-6,3],[-2,-6,3]],'#b8babe','#6c6e74',.8);Q([[-2,-6,3],[57,-6,3],[57,-6,0],[-2,-6,0]],'#8a8c91','#6c6e74',.6);
  // kanopi merah di atas etalase
  Q([[-2,0,28],[58,0,28],[58,-6,25],[-2,-6,25]],'#cc3a2e','#6a1c16',1);for(let a=-1;a<58;a+=1.6)Ln([S(a,0,28),S(a,-6,25)],'#a52a20',.5);Q([[-2,-6,25],[58,-6,25],[58,-6,23.6],[-2,-6,23.6]],'#eef0f4','#6a1c16',.6);
  // papan nama di dinding atas
  {const [px,py]=S(3,0,33.6);c.save();c.translate(px,py);c.transform(1,.5,0,1,0,0);B(0,0,50,6,'#fbfbf8','#7a1f18',.7);R(1,1,3.4,2,'#d0302a');R(1,3,3.4,2,'#f4f4f4');c.font='800 4.4px "Sofia Sans Semi Condensed","Segoe UI",sans-serif';c.textBaseline='middle';c.fillStyle='#c0262a';c.fillText('KOPDES MERAH PUTIH',6,3.2);c.restore()}
  // atap seng merah: belakang, depan, tutup bubungan, list ujung kanan
  Q([[-o,Bd/2,Hd+Rf],[A+o,Bd/2,Hd+Rf],[A+o,Bd+o,Hd],[-o,Bd+o,Hd]],'#a93027','#5a1a14',1);for(let a=-o+1;a<A+o;a+=1.6)Ln([S(a,Bd/2,Hd+Rf),S(a,Bd+o,Hd)],'#8e261f',.5);
  Q([[-o,-o,Hd-1],[A+o,-o,Hd-1],[A+o,Bd/2,Hd+Rf],[-o,Bd/2,Hd+Rf]],'#d63c2f','#5a1a14',1.2);for(let a=-o+1;a<A+o;a+=1.6)Ln([S(a,-o,Hd-1),S(a,Bd/2,Hd+Rf)],'#ad2d23',.55);for(let a=-o+.6;a<A+o;a+=6.4)Ln([S(a,-o,Hd-1),S(a,Bd/2,Hd+Rf)],'rgba(255,190,170,.25)',.5);
  Ln([S(-o,Bd/2,Hd+Rf),S(A+o,Bd/2,Hd+Rf)],'#e45a4c',1.6);Ln([S(A+o,-o,Hd-1),S(A+o,Bd/2,Hd+Rf),S(A+o,Bd+o,Hd)],'#8e261f',1.8);Ln([S(-o,-o,Hd-1),S(A+o,-o,Hd-1)],'#7a1f18',1.2)}
/* rumah pohon: pohon tua, dek berpagar, pondok kayu beratap sirap, tangga, tangga tali, lentera. (x,y) = kaki tangga */
const DUDUK3=[[94,209],[134,229],[196,222]];
const LENTERA3=[[-96,-84],[-40,-96],[104,-86],[140,-92],[-82,6],[-50,22],[-18,30]];
function rumahPohon(x,y){const D0=46,Zp=44,ox=x-258+60,oy=y-81,S=iso(ox,oy),r=rng(x*3+y),Q=(l,f,s,w)=>PQ(S,l,f,s,w),KK='#2c1a10',[tx,ty]=S(30,30);
  E(tx-10,ty+4,96,30,'rgba(10,20,15,.35)');
  // akar dan batang
  P([[tx-26,ty+5],[tx+26,ty+5],[tx+15,ty-12],[tx-15,ty-12]],'#6e4a30',KK,1.2);for(const d of [-18,-6,8,19])Ln([[tx+d*.6,ty-8],[tx+d,ty+4]],'#4a2e1a',1.4);
  const batang=(y0,y1)=>{P([[tx-17,y0],[tx+17,y0],[tx+12,y1],[tx-12,y1]],'#6e4a30',KK,1.2);R(tx+3,y1,8,y0-y1,'#5a3a24');for(let i=0;i<14;i++){const yy=y1+r()*(y0-y1);R(tx-12+r()*20,yy,1.2,6+r()*10,'#4a2e1a')}};
  batang(ty,ty-176);
  for(const [a,b,c2,d] of [[-12,-150,-96,-168],[12,-150,96,-160],[-6,-170,-48,-196],[8,-172,50,-200],[-12,-150,-70,-150],[12,-152,74,-148]]){c.lineCap='round';Ln([[tx+a,ty+b],[tx+c2,ty+d]],KK,8);Ln([[tx+a,ty+b],[tx+c2,ty+d]],'#6e4a30',6)}
  // tajuk besar
  for(const [a,b,q] of [[0,-236,46],[-56,-222,40],[56,-222,42],[-96,-196,36],[96,-196,38],[-28,-200,40],[30,-200,40],[-120,-160,30],[120,-162,32],[-72,-170,34],[72,-170,36],[0,-176,34],[-112,-122,34],[112,-120,36],[-66,-128,32],[66,-130,32],[-140,-136,26],[142,-134,26]])rimbun(tx+a,ty+b,q,q*.82,tx+a*7+b);
  // tali dan lentera gantung di dahan
  for(const [a,b] of LENTERA3.slice(0,4)){Ln([[tx+a,ty+b-18],[tx+a,ty+b-7]],'#2a1e14',.8);lenteraG(tx+a,ty+b)}
  // tiang penyangga dan dek
  for(const [a,b] of [[0,0],[D0,0],[D0,D0],[0,D0]])Q([[a-1,b,0],[a+1,b,0],[a+1,b,Zp],[a-1,b,Zp]],'#5e3b22',KK,.8);Ln([S(0,0,6),S(14,14,Zp-2)],'#5e3b22',2);Ln([S(D0,0,6),S(32,14,Zp-2)],'#5e3b22',2);
  Q([[0,0,Zp-4],[D0,0,Zp-4],[D0,0,Zp],[0,0,Zp]],'#5e3b22',KK,1);Q([[D0,0,Zp-4],[D0,D0,Zp-4],[D0,D0,Zp],[D0,0,Zp]],'#4a2e1a',KK,1);
  Q([[0,0,Zp],[D0,0,Zp],[D0,D0,Zp],[0,D0,Zp]],'#8a5a33',KK,1.2);for(let b=2;b<D0;b+=3)Ln([S(0,b,Zp),S(D0,b,Zp)],'#74482a',.6);
  batang(ty-Zp-4,ty-118);
  const pagar=(p0,p1,n,cel)=>{for(let i=0;i<=n;i++){const t=i/n,a=p0[0]+(p1[0]-p0[0])*t,b=p0[1]+(p1[1]-p0[1])*t;if(cel&&cel(a,b))continue;Ln([S(a,b,Zp),S(a,b,Zp+9)],'#6a4128',1.4)}Ln([S(...p0,Zp+9),S(...p1,Zp+9)],'#8a5a33',2);Ln([S(...p0,Zp+9),S(...p1,Zp+9)],'#4a2e1a',.5)};
  pagar([0,D0],[0,0],14);pagar([0,D0],[D0,D0],14);
  // pondok kayu di atas dek
  const [a0,a1,b0,b1,h]=[4,24,16,38,26],z0=Zp,z1=Zp+h;
  Q([[a0,b0,z0],[a1,b0,z0],[a1,b0,z1],[a0,b0,z1]],'#9a6234',KK,1);for(let z=z0+3;z<z1;z+=3)Ln([S(a0,b0,z),S(a1,b0,z)],'#7b4b2c',.5);
  Q([[a1,b0,z0],[a1,b1,z0],[a1,b1,z1],[a1,b0,z1]],'#7b4b2c',KK,1);for(let z=z0+3;z<z1;z+=3)Ln([S(a1,b0,z),S(a1,b1,z)],'#5e3b22',.5);
  Q([[a0,b0,z1],[a1,b0,z1],[(a0+a1)/2,b0,z1+13]],'#a86c3c',KK,1);
  Q([[11,b0,z0],[17,b0,z0],[17,b0,z0+16],[11,b0,z0+16]],'#6a4128',KK,1);Q([[12.5,b0,z0+11],[15.5,b0,z0+11],[15.5,b0,z0+14],[12.5,b0,z0+14]],'#ffd98a');
  for(const a of [5.5,19])Q([[a,b0,z0+8],[a+4,b0,z0+8],[a+4,b0,z0+14],[a,b0,z0+14]],'#ffd98a','#4a2e1a',.8);
  Q([[a1,24,z0+8],[a1,30,z0+8],[a1,30,z0+15],[a1,24,z0+15]],'#ffd98a','#4a2e1a',.8);{const [p,q]=S(14,b0,z1+6);E(p,q,2.6,2.6,'#ffd98a','#4a2e1a',.8)}
  const m=(a0+a1)/2,o=2;Q([[a0-o,b0-o,z1-1],[m,b0-o,z1+13],[m,b1+o,z1+13],[a0-o,b1+o,z1-1]],'#6a3424',KK,1);
  Q([[m,b0-o,z1+13],[a1+o,b0-o,z1-1],[a1+o,b1+o,z1-1],[m,b1+o,z1+13]],'#8a4630',KK,1);for(let b=b0;b<b1+o;b+=2.4)Ln([S(m,b,z1+13),S(a1+o,b,z1-1)],'#6a3424',.5);for(let t=.2;t<1;t+=.2)Ln([S(m+(a1+o-m)*t,b0-o,z1+13-14*t),S(m+(a1+o-m)*t,b1+o,z1+13-14*t)],'#5a2a1c',.5);
  Q([[19,28,z1+2],[22,28,z1+2],[22,28,z1+15],[19,28,z1+15]],'#6a5a52',KK,.8);Q([[22,28,z1+2],[22,31,z1+2],[22,31,z1+15],[22,28,z1+15]],'#54463f',KK,.8);Q([[19,28,z1+15],[22,28,z1+15],[22,31,z1+15],[19,31,z1+15]],'#2a2220',KK,.6);
  // tong kayu di belakang dek
  {const [p,q]=S(34,40,Zp);RR(p-4,q-10,8,10,2,'#8a5a33',KK,.8);R(p-4,q-7,8,1,'#4a4a48');R(p-4,q-3,8,1,'#4a4a48')}
  // bangku tunggul tempat duduk di dek, sama dengan TEMPAT3
  for(const [a,b] of DUDUK3){const X=x-258+a,Y=y-331+b;E(X,Y-1,7,2.6,'rgba(20,12,8,.4)');RR(X-6,Y-8,12,7,2,'#7a4a2a',KK,.8);E(X,Y-8,6,2.4,'#b08050',KK,.7);E(X,Y-8,3,1.1,null,'#7a4a2a',.5)}
  // pagar depan, celah untuk tangga dan tangga tali
  pagar([0,0],[D0,0],14,(a)=>a>20&&a<28);pagar([D0,0],[D0,D0],14,(a,b)=>b>3&&b<15);
  // tangga kayu turun ke tanah
  for(let i=10;i>=0;i--){const a=D0+i*4,z=Zp-i*4;Q([[a,4,z],[a+4,4,z],[a+4,14,z],[a,14,z]],'#a46a3a',KK,.8);Q([[a+4,4,z],[a+4,14,z],[a+4,14,z-4],[a+4,4,z-4]],'#6a4128',KK,.6)}
  for(const b of [4,14]){Ln([S(D0,b,Zp+9),S(D0+44,b,9)],'#8a5a33',2);for(let i=0;i<=11;i+=2)Ln([S(D0+i*4,b,Zp-i*4),S(D0+i*4,b,Zp-i*4+9)],'#6a4128',1.2)}
  // tangga tali
  for(const a of [22.5,26.5])Ln([S(a,0,Zp),S(a,0,0)],'#c9a46a',1);for(let z=4;z<Zp;z+=5)Ln([S(22.5,0,z),S(26.5,0,z)],'#a8844a',1);
  // lentera di bawah dek
  for(const [a,b] of LENTERA3.slice(4)){const X=tx+a,u=(X-ox)/2;Ln([[X,oy+u-Zp+4],[X,ty+b-7]],'#2a1e14',.8);lenteraG(X,ty+b)}}
function lenteraG(x,y){E(x,y+2,5.5,2,'rgba(255,200,120,.25)');B(x-2,y-8,4,2,'#3a3f48','#1b1f28',.5);RR(x-4,y-6,8,10,3,'#ffe3a0','#8a6a3a',.8);R(x-3,y-4,6,1,'rgba(160,110,50,.5)');R(x-3,y,6,1,'rgba(160,110,50,.5)');B(x-2,y+4,4,1.6,'#3a3f48','#1b1f28',.5)}
Object.assign(D,{kopdes,rumahPohon});
/* benda jalur 3 dalam koordinat jalur; rumah pohon dan Kopdes diurutkan menurut kaki terbawahnya */
const BARU3=[['rumahPohon',258,331],['kopdes',330,538],
 ...[[60,96,70,38],[96,60,64,36],[300,70,70,40],[352,96,64,38],[408,140,72,40],[420,250,66,38],[392,320,60,34],[440,360,70,40],[70,560,66,38],[40,608,70,40],[430,600,70,40],[380,622,64,36],[150,614,66,38],[60,330,62,36],[70,250,64,36]].map(([x,y,h,w])=>['cemara',x,y,h,w]),
 ['pohon',380,196,64,46],['pohon',30,400,58,42],['pohon',236,620,60,44],
 ...[[300,300,22,18],[110,540,20,16],[410,420,22,18],[455,540,20,16]].map(([x,y,w,h])=>['perdu',x,y,w,h]),
 ...[[180,320,12],[60,360,10],[340,360,14]].map(([x,y,w])=>['batu',x,y,w]),['tunggul',40,530,12],['lampu',92,456]].map(a=>[a[0],V3(a[1]),...a.slice(2)]);
const TEMPAT3=DUDUK3.map(([x,y],i)=>T('dek','dk'+i,2,V3(x),y,'d',0,V3(x),y));
/* cahaya jalur 3: lentera, etalase Kopdes */
function cahaya3(x){const [tx,ty]=iso(V3(258)-258+60,331-81)(30,30);for(const [a,b] of LENTERA3)sinarB(x,tx+a,ty+b,40,'255,190,110',.7);sinarB(x,tx-50,ty-50,60,'255,190,110',.55);for(const [a,b] of [[-73,-60],[-46,-50],[-18,-58]])sinarB(x,tx+a,ty+b,12,'255,215,140',.9);
  const S=iso(V3(330)-176,538-88);for(const a of [8,22,36,50]){const [p,q]=S(a,-4,10);sinarB(x,p,q,30,'255,225,170',.5)}{const [p,q]=S(77,-8,6);sinarB(x,p,q,34,'235,240,255',.4)}sinarB(x,V3(92),412,60,'215,155,80',.7)}

const TEMPAT=[...TEMPAT0,...TEMPAT3,
 ...[[92,168],[140,168],[218,150],[190,192],[238,192],[202,118]].flatMap(([x,y])=>[T('kafe','m'+x,1,x-13,y+3,'d',0,x-13,y+14),T('kafe','m'+x,1,x+13,y+3,'d',0,x+13,y+14)]),
 ...[112,135,158].map(x=>T('kafe','bar',1,x,146,'u',1)),
 ...[120,144,168].map((x,i)=>T('gym','tm'+i,1,x,326,'u',1,x,336)),T('gym','ab0',1,232,310,'d',1,232,330),T('gym','ab1',1,195,384,'d',1,195,372),T('gym','ab2',1,84,352,'d',1,96,352),
 T('tinju','sk0',1,132,494,'r',1),T('tinju','sk1',1,188,494,'l',1),T('tinju','ring',1,138,530,'r',1,198,512),T('tinju','ring',1,162,530,'l',1,198,512),
 T('tapa','tp0',2,TX+312,238,'d',0,TX+312,300),T('tapa','tp1',2,TX+190,202,'d',0,TX+160,230),T('tapa','tp2',2,TX+310,304,'d',0,TX+300,336),
 T('pancing','pc0',2,TX+232,282,'u',1,TX+160,300),T('pancing','pc1',2,TX+225,336,'u',1),T('pancing','pc2',2,TX+150,284,'u',1),
 ...PONDOK.map(([x,y,a],i)=>T('pondok',a?'pdT':'pd'+i,2,x,y,'d',0,x,y+36)),
 ...[[62,296],[128,296],[58,332],[131,332],[95,351]].map(([x,y])=>T('log','f9',2,TX+x,y,'d',0,TX+x+(x<95?10:x>95?-10:0),y+(y>340?-12:8)))];
const BARU=[
 // jalur kiri: pepohonan, bangku, sepeda, panel surya, pagar tanaman, payung kafe
 ...[45,98,150,200,252].map(y=>['pohon',15,y,52,37]),['perdu',7,302,14,14],['perdu',26,302,15,15],
 ...[62,110,170,220,272].map(x=>['pohon',x,30,52,37]),['perdu',42,28,16,15],['perdu',88,27,14,14],['perdu',140,26,18,15],['perdu',195,26,16,14],['perdu',297,27,16,15],['kotakB',247,32],
 ['bangku',140,52],['bangku',198,52],['bangku',298,52],['sepedaD',80,52],['sepedaD',91,52],['sepedaD',102,52],
 ['pohon',15,398,58,40],['sepeda',26,435],['sepeda',26,456,'#50607f'],['sepeda',26,477],['pohon',15,526,56,38],['surya',19,566],['surya',19,600],
 ['pohon',268,497,60,44],['perdu',291,457,18,16],['pagar',250,494,[[250,470,44,24]]],
 ...[15,90,135,210,290].map(x=>['pohon',x,652,52,37]),['perdu',50,640,20,16],['perdu',166,640,18,15],['perdu',237,642,16,14],['perdu',257,642,16,14],
 ...[80,137,193,250].map(x=>['pot',x,236,'b']),['bangkuP',110,234],['bangkuP',223,234],['payung',190,192],['payung',238,192],
 ['pagar',73,414,[[73,400,62,14]]],['pagar',190,414,[[190,400,60,14]]],['pagar',258,304,[[258,276,17,28]]],['pagar',258,412,[[258,356,17,56]]],
 ['speedbag',226,566],['pagar',240,582,[[240,542,60,16],[240,542,14,40]]],
 // jalur kanan: pondok, dermaga, warung, api unggun
 ['pondok',TX+183,457,0,0],['pondok',TX+327,442,1,1],['pondok',TX+283,566,0,2],['dermaga',TX+186,318],
 ['warung',TX+33,296,1],['tiang',TX+70,272,50],['kabel',TX+30,246,TX+68,224,5],['lentera',TX+84,266,18],['lentera',TX+371,432,16],
 ['api',TX+95,318],...[[40,297,20],[128,297,-20],[40,334,28],[131,334,-28],[95,355,0]].map(([x,y,g])=>['kayu',TX+x,y,g,33,11]),['tumpuk',TX+26,178],
 ['tenda',TX+44,530,1,BIRU],
 ...[[190,207,36],[176,250,20],[313,243,34],[268,255,12],[312,326,42],[268,340,34],[216,330,16],[338,322,18],[226,130,18],[240,152,20],[222,165,20],[238,180,22],[214,193,18],
   [318,172,20],[332,192,22],[314,210,18],[334,222,22],[326,240,18],[307,64,14],[56,564,14],[232,436,10],[306,584,30]].map(([x,y,w],i)=>i<20?['bongkah',TX+x,y,w,i<8||i==18?1:0]:['batu',TX+x,y,w]),
 ...[[72,192,70,38],[108,193,72,40],[160,181,64,38],[20,442,78,40],[135,432,70,38],[165,388,54,32],[196,378,50,30],[272,405,58,34],[365,345,64,38],[394,528,66,38],
   [90,527,70,38],[125,548,74,40],[78,598,74,40],[148,606,72,40],[198,582,72,40],[105,642,70,40]].map(([x,y,h,w])=>['cemara',TX+x,y,h,w]),
 ['pohon',TX+196,170,64,46],['pohon',TX+362,200,64,46],...BARU0.map(geser0),...BARU3,
 ...[[60,121,11],[48,437,14,1],[5,531,12],[394,311,10],[232,556,9],[244,553,8]].map(([x,y,w,a])=>['tunggul',TX+x,y,w,a]),
 ...[[50,394,22,18],[338,342,20,16],[285,344,22,16],[348,522,22,18]].map(([x,y,w,h])=>['perdu',TX+x,y,w,h]),
];

function gambar(S=2,buat=(w,h)=>Object.assign(document.createElement('canvas'),{width:w,height:h})){
  const m=buat(W,H);c=m.getContext('2d',{willReadFrequently:true});path(TANAH);c.fill();c.lineWidth=6;c.stroke();mask=c.getImageData(0,0,W,H).data;
  const t0=buat(W*S,H*S);c=t0.getContext('2d',{willReadFrequently:true});/* digambar CPU: ribuan goresan kecil jauh lebih cepat daripada lewat GPU */c.scale(S,S);rumput();sungai();tanah();pelataran();jembatan();gedung();semakHutan();
  const z=a=>a[0]=='kabel'?Math.max(a[2],a[4])+45:a[2],l=[...BENDA.filter(a=>!DIKORIDOR(a)).map(a=>[a,L1]),...BARU.map(a=>[a,0])].map((q,i)=>[z(q[0]),i,q]).sort((a,b)=>a[0]-b[0]||a[1]-b[1]).map(a=>a[2]),g=([a,d])=>{if(d){c.save();c.translate(d,0)}D[a[0]](...a.slice(1));if(d)c.restore()};
  l.filter(q=>q[0][0]=='hutan'&&q[1]).forEach(q=>D.hutan(...q[0].slice(1)));tajuk();
  /* peta lama bergeser L1 ke kanan; jalur baru di kiri dan kanannya */
  const cv=buat((WR+L0)*S,H*S);c=cv.getContext('2d',{willReadFrequently:true});c.drawImage(t0,(L0+L1)*S,0);c.scale(S,S);c.translate(L0,0);
  clip(()=>{c.beginPath();c.rect(-L0,0,L0,H)},dasar0);clip(()=>{c.beginPath();c.rect(0,0,L1,H)},dasar1);clip(()=>{c.beginPath();c.rect(L1+W,0,WB-L1-W,H)},dasar2);tepi2();koridor();dasar3();
  l.filter(q=>q[0][0]!='hutan').forEach(g);
  // serat halus dan warna sedikit diredam, seperti ilustrasi
  const n=buat(192,192),x=n.getContext('2d'),r=rng(99);for(let i=0;i<192*192;i++){const v=r();x.fillStyle=v<.5?`rgba(0,0,0,${(.5-v)*.13})`:`rgba(255,255,240,${(v-.5)*.12})`;x.fillRect(i%192,i/192|0,1,1)}
  c.setTransform(1,0,0,1,0,0);c.globalCompositeOperation='saturation';c.globalAlpha=.05;c.fillStyle='#808080';c.fillRect(0,0,cv.width,cv.height);c.globalCompositeOperation='source-over';c.globalAlpha=1;c.fillStyle=c.createPattern(n,'repeat');c.fillRect(0,0,cv.width,cv.height);return cv}
/* ---------- bahan untuk Dashboard: peta tiga ukuran, siluet benda tinggi, lapisan cahaya ---------- */
const kanvas=(w,h)=>Object.assign(document.createElement('canvas'),{width:w,height:h});
/* setengah lebar dan tinggi benda yang bisa menutupi orang di belakangnya */
const TINGGI={pohon:a=>[(a[4]??34)/2+4,(a[3]??52)+4],pohonB:a=>[a[4]*.6+6,a[3]*1.2],cemara:a=>[(a[4]??40)/2+5,(a[3]??74)+3],lampu:()=>[7,50],warung:()=>[36,73],patung:()=>[10,47],tiang:a=>[4,(a[3]??46)+2],payung:()=>[18,40],speedbag:()=>[10,46],pondok:a=>a[3]?[50,82]:[44,12]};
const APIP=BENDA.filter(a=>a[0]=='api').map(a=>[a[1],a[2]]),LAMPION=BENDA.filter(a=>a[0]=='kabel').flatMap(a=>bohlam(...a.slice(1))),WARUNG=BENDA.filter(a=>a[0]=='warung').map(a=>[a[1],a[2]]);
/* yang sama dalam koordinat peta baru, untuk efek di Dashboard */
const APIX=[...APIP.map(([a,b])=>[X(a),b]),API2],LAMPIX=[...LAMPION.map(([a,b])=>[X(a),b]),...BOHLAM2];
const RUANG=[[241,124,194,119],[98,180,141,67],[441,164,139,83],[98,102,117,48],[460,103,120,30]];
/* titik cahaya bulat pada konteks x */
const sinarB=(x,a,b,r,k,q)=>{const g=x.createRadialGradient(a,b,0,a,b,r);g.addColorStop(0,`rgba(${k},${q})`);g.addColorStop(.45,`rgba(${k},${q*.42})`);g.addColorStop(1,`rgba(${k},0)`);x.fillStyle=g;x.fillRect(a-r,b-r,r*2,r*2)};
/* dikalikan ke seluruh gambar: pool 1 siang keemasan, senja di atas sungai, pool 2 selalu malam dengan cahaya api dan lampion */
function lapisCahaya(){const s=kanvas(W/2|0,H/2),x=s.getContext('2d');x.scale(s.width/W,.5);const g=x.createLinearGradient(0,0,W,0);for(const [a,k] of [[0,'#fff4de'],[640,'#fff0da'],[705,'#f3d3c4'],[755,'#b596b8'],[810,'#7580b8'],[880,'#5868a8'],[W,'#4a5a9c']])g.addColorStop(a/W,k);x.fillStyle=g;x.fillRect(0,0,W,H);
  x.globalCompositeOperation='multiply';for(const a of RUANG){x.fillStyle='#d3cddb';x.fillRect(...a)}
  x.globalCompositeOperation='lighter';for(const [a,b] of APIP)sinarB(x,a,b-6,112,'215,150,70',.95);for(const [a,b] of WARUNG)sinarB(x,a,b-26,52,'200,140,70',.7);for(const [a,b] of LAMPION)sinarB(x,a,b,26,'170,130,70',.42);for(const [a,b,r] of [[900,340,110],[1150,420,120],[1200,235,90]])sinarB(x,a,b,r,'50,70,110',.5);return s}
/* berkas cahaya miring bertepi lembut */
function berkas(x,a,b,w,l,m,k,q){for(let i=0;i<5;i++){const d=w*.09*i,g=x.createLinearGradient(0,b,0,b+l);g.addColorStop(0,`rgba(${k},${q/5})`);g.addColorStop(.35,`rgba(${k},${q/6.5})`);g.addColorStop(1,`rgba(${k},0)`);x.fillStyle=g;x.beginPath();x.moveTo(a+d,b);x.lineTo(a+w-d,b);x.lineTo(a+w-d+m,b+l);x.lineTo(a+d+m,b+l);x.fill()}}
function sinarJendela(){const s=kanvas(W/2|0,H/2),x=s.getContext('2d');x.scale(s.width/W,.5);for(const [R0,l,y,h] of [[RUANG[0],[246,272,298,366,392,418],124,112],[RUANG[1],[100,126,178,200],180,64],[RUANG[2],[464,490,516,542],164,76],[RUANG[3],[110,136,162,188],102,46]]){x.save();x.beginPath();x.rect(...R0);x.clip();for(const a of l){berkas(x,a,y,10.5,h,h*.42,'255,214,138',.62);berkas(x,a+12.5,y,10.5,h,h*.42,'255,214,138',.62)}x.restore()}return s}
/* lapisan selebar peta lama digeser ke peta baru; isi menggambar bagian jalur baru dalam koordinat peta */
function geser(s,isi){const k=s.width/W,o=kanvas(Math.round((WR+L0)*k),s.height),x=o.getContext('2d');x.drawImage(s,(L0+L1)*k,0,W*k,s.height);if(isi){x.save();x.scale(k,s.height/H);x.translate(L0,0);isi(x);x.restore()}return o}
function cahayaJalur(x){x.fillStyle='#fff4de';x.fillRect(-L0,0,L0+L1+1,H);{const g=x.createLinearGradient(L1+W-1,0,L1+W+170,0);g.addColorStop(0,'#4a5a9c');g.addColorStop(.22,'#3a467c');g.addColorStop(1,'#4a5a9c');x.fillStyle=g;x.fillRect(L1+W-1,0,WR,H)}
  x.globalCompositeOperation='multiply';x.fillStyle='#d9d3df';for(const [a,b,w,h] of [KAFE,GYM,SAS,[U(110),47,198,110],[U(64),288,192,100],[U(96),466,176,100]])x.fillRect(a,b,w,h);
  x.globalCompositeOperation='lighter';for(const [a,b] of LENTERA)sinarB(x,a,b,62,'215,155,80',.8);for(const [a,b] of BOHLAM2)sinarB(x,a,b,26,'200,145,80',.5);for(const [a,b] of PONDOK)sinarB(x,a,b-26,66,'210,150,80',.78);
  sinarB(x,API2[0],API2[1]-6,96,'255,150,60',.8);sinarB(x,AIR.x+AIR.w/2,170,110,'70,110,150',.55);sinarB(x,TX+260,250,140,'50,70,110',.5);cahaya0(x);cahaya3(x);x.globalCompositeOperation='source-over'}
/* jalur kiri: sinar matahari hanya lewat kaca gym; coffee shop dan sasana tidak berjendela, diterangi lampu gantung */
function jendelaJalur(x){x.save();x.beginPath();x.rect(72,295,180,106);x.clip();for(const a of [116,140])berkas(x,a,295,10.5,96,40,'255,214,138',.5),berkas(x,a+12.5,295,10.5,96,40,'255,214,138',.5);x.restore();
  for(const [a,b,r] of [[95,166,20],[140,166,20],[218,148,20],[202,116,18],[132,122,26],[115,96,16]])sinarB(x,a,b,r,'255,205,130',.32);
  for(const [a,b,r] of [[148,526,46],[145,486,22],[219,540,20],[100,520,20]])sinarB(x,a,b,r,'255,225,170',.26)}
function sinarLangit(l,k,q){const s=kanvas(W/2|0,H/2),x=s.getContext('2d');x.scale(s.width/W,.5);for(const [a,w,p] of l)berkas(x,a,-10,w,p,p*.5,k,q);return s}
const bulat=(w,h,k,q)=>{const s=kanvas(w,h),x=s.getContext('2d');x.scale(1,h/w);sinarB(x,w/2,w/2,w/2,k,q);return s};
let Z=null;
async function siap(){if(Z)return Z;await JALUR_SIAP;await new Promise(r=>setTimeout(r,30));const m0=gambar(2),kecil=(s,w,h)=>{const k=kanvas(w,h),x=k.getContext('2d');x.imageSmoothingQuality='high';x.drawImage(s,0,0,w,h);return k},m=kecil(m0,(WR+L0)*2,H*2),m1=kecil(m0,WR+L0,H),m2=kecil(m1,(WR+L0)>>1,H>>1);
  polos=1;const tinggi=[...BENDA.filter(a=>!DIKORIDOR(a)).map(a=>[a,L1]),...BARU.map(a=>[a,0])].filter(([a])=>TINGGI[a[0]]).map(([a,d])=>{const [u,v]=TINGGI[a[0]](a),x=Math.floor(a[1]-u),y=Math.floor(a[2]-v),w=Math.ceil(u*2),h=Math.ceil(v+4),s=kanvas(w*2,h*2);c=s.getContext('2d');c.scale(2,2);c.translate(-x,-y);D[a[0]](...a.slice(1));c.setTransform(1,0,0,1,0,0);c.globalAlpha=1;c.globalCompositeOperation='source-in';c.drawImage(m,-(x+d+L0)*2,-y*2);return {s,x:x+d+L0,y,w,h,z:a[2]-3}});polos=0;
  const nyala=kanvas(60,72);c=nyala.getContext('2d');c.scale(2,2);D.nyala(15,34);
  return Z={peta:z=>z>1.05?m:z>.52?m1:m2,tinggi,nyala,cahaya:geser(lapisCahaya(),cahayaJalur),jendela:geser(sinarJendela(),jendelaJalur),
    siang:[geser(sinarLangit([[190,46,560]],'255,226,160',.2)),geser(sinarLangit([[330,80,600]],'255,226,160',.18))],bulan:[geser(sinarLangit([[850,60,560],[1120,90,600]],'150,180,255',.2),x=>berkas(x,TX+60,-10,50,520,260,'150,180,255',.2)),geser(sinarLangit([[980,44,520],[1270,56,480]],'150,180,255',.2),x=>berkas(x,TX+250,-10,44,500,250,'150,180,255',.2))],
    kabut:bulat(300,96,'150,178,225',.3),awan:awanSprite(),kunang:bulat(28,28,'190,255,110',.8),lampion:bulat(32,32,'255,214,130',.75),asap:bulat(20,20,'200,208,222',.5),...hewan()}}

/* ---------- kupu-kupu dan burung ---------- */
const BUNGA=[[138,382],[212,382],[234,381],[111,564],[139,566],[213,565],[240,564],[292,489],[98,292],[232,292]];
const HINGGAP=[[150,390],[206,446],[176,474],[322,410],[354,478],[470,446],[528,392],[498,474],[250,526],[430,524],[92,526],[330,566],[590,528],[58,338],[620,338],[352,350]].map(([a,b])=>[a+L1,b]);
function hewan(){const J=[['#8a5f3c','#c9a377','#5c3d28'],['#4f7fb8','#e8d9c2','#335a8c'],['#8f97a6','#c9ced6','#666f80'],['#d9a13a','#f3e0a4','#8a6424']];
  return {burung:J.map(([a,b,d])=>{const kepala=(f,y)=>{f(a,8,y,3,3);f('#16131c',9,y+1);f('#e8973a',11,y+1,2,1)};return {
    diri:spr(15,12,f=>{f(a,3,5,7,3);f(b,5,7,4,2);f(d,3,5,4,2);f(d,1,4,2,2);kepala(f,2);f('#c9853a',6,9,1,1)}),
    patuk:spr(15,12,f=>{f(a,3,5,7,3);f(b,5,7,3,2);f(d,3,5,4,2);f(d,1,3,2,2);f(a,9,6,3,3);f('#16131c',10,7);f('#e8973a',11,9,1,1);f('#c9853a',6,9,1,1)}),
    naik:spr(15,12,f=>{f(a,3,6,7,2);f(b,5,7,4,1);f(d,1,6,2,1);f(d,4,1,3,5);f(a,5,3,3,3);kepala(f,4)}),
    turun:spr(15,12,f=>{f(a,3,5,7,2);f(b,5,6,4,1);f(d,1,5,2,1);f(a,4,6,4,2);f(d,4,8,3,2);kepala(f,3)})}})}}
const acak=(a,b)=>a+Math.random()*(b-a);
function terbang(b,s){b.st=s;b.f=0;b.ax=acak(150,270)*(Math.random()<.7?-1:1);b.ay=-acak(30,120);b.kiri=s=='datang'?b.ax>0:b.ax<0}
function gerak(t,dt){const L=t.burung??=[0,1,2,3].map(i=>{const [x,y]=HINGGAP[(i*5+3)%16];return {i,st:i<2?'tanah':'jauh',t:acak(5,20),x,y,f:0,h:1,kiri:i%2}});
  for(const b of L){b.t-=dt;if(b.st=='jauh'){if(b.t<0){const l=HINGGAP.filter(q=>!L.some(o=>o!=b&&Math.hypot(o.x-q[0],o.y-q[1])<30)&&![...t.ps].some(p=>Math.hypot(p.x-L0-t.x-q[0],p.y-t.y-q[1])<34));if(l.length){[b.x,b.y]=l[Math.random()*l.length|0];terbang(b,'datang')}else b.t=3}}
    else if(b.st!='tanah'){b.f+=dt/3.4;if(b.f>=1){b.f=0;b.h=1;const d=b.st=='datang';b.st=d?'tanah':'jauh';b.t=d?acak(14,34):acak(8,26)}}
    /* melompat kecil dan mematuk; terbang kalau ada yang lewat dekat */
    else{let dekat=false;for(const p of t.ps)if(p.path&&Math.hypot(p.x-L0-t.x-b.x,p.y-t.y-b.y)<24){dekat=true;break}if(b.t<0||dekat){terbang(b,'pergi');continue}if((b.h-=dt)<0){b.h=acak(.5,2.2);b.p=Math.random()<.5;if(!b.p){const a=acak(-7,7);b.kiri=a<0;b.x+=a;b.y+=acak(-2,2);b.l=.22}}if(b.l>0)b.l-=dt}}}
function gambarBurung(x,t,tm,s,udara){for(const b of t.burung||[]){const S=Z.burung[b.i%4];if(b.st=='jauh'||(b.st!='tanah')!=udara)continue;let X=b.x,Y=b.y,al=0,g=S.diri,op=1;if(udara){const q=b.st=='datang'?1-b.f:b.f,e=q*q*(3-2*q)*.4+q*q*.6;X+=b.ax*e;Y+=b.ay*e*.4;al=96*e+(q>.03?3:0);g=Math.sin(tm*(q>.6?17:24)+b.i)>0?S.naik:S.turun;op=Math.min(1,(1-q)*5)}else{if(b.l>0)al=Math.sin(b.l/.22*3.14)*3;else if(b.p&&b.h%.5>.22)g=S.patuk}
    X+=t.x;Y+=t.y;x.globalAlpha=op*(udara?.16:.28);x.fillStyle='#1a1426';x.beginPath();x.ellipse(X,Y,4.5*s,1.5*s,0,0,7);x.fill();x.globalAlpha=op;x.save();x.translate(X,Y-al);x.scale(b.kiri?-s:s,s);x.drawImage(g,-7,-10);x.restore()}x.globalAlpha=1}
const KUPU=[['#f08a2c','#ffd08a'],['#f4f1ff','#c9d2ff'],['#5aa7ee','#bfe3ff'],['#ffd24a','#fff0ae'],['#e878a8','#ffd0e2'],['#f4f1ff','#ffe6a0']];
function kupu(x,t,tm,s){KUPU.forEach(([k,k2],n)=>{const u=tm/8.5+n*1.37,i=Math.floor(u),f=u-i,h=j=>{const q=BUNGA[(n*3+j*7+(j*j)%5)%10];return [(n%2?M(q[0]):q[0])+L1,q[1]]},A=h(i),B=h(i+1),g=Math.max(0,(f-.5)*2),e=g*g*(3-2*g),di=g==0,o=di?.25:1,X=t.x+A[0]+(B[0]-A[0])*e+Math.sin(tm*1.9+n*2)*(di?2:9),Y=t.y+A[1]+(B[1]-A[1])*e+Math.sin(tm*2.7+n)*(di?1:6)-Math.sin(g*3.14)*22,w=1.1+Math.abs(Math.sin(tm*(di?2.2:13)+n))*3.1;
  x.fillStyle='rgba(26,20,38,.2)';x.fillRect(X-2*s,Y+(6+Math.sin(g*3.14)*18)*s,4*s,1.2*s);x.save();x.translate(X,Y);x.scale(s,s);const sayap=(d,k)=>{x.fillStyle=k;x.beginPath();for(const m of [-1,1]){x.moveTo(0,-1-d);x.lineTo(m*(w*.75+d),-4.4-d);x.lineTo(m*(w*1.25+d),-3.2-d);x.lineTo(m*(w*1.1+d),-.3);x.lineTo(m*(w*.95+d),1.1);x.lineTo(m*(w*.6+d*.6),3.4+d);x.lineTo(0,1.2+d)}x.fill()};sayap(.75,'#3a2530');sayap(0,k);x.fillStyle=k2;for(const m of [-1,1])x.fillRect(m*w*.72-.5,-2.6,1,1.3);x.fillStyle='#2a1a22';x.fillRect(-.45,-2.6,.9,5);x.fillRect(-1.2,-4,.5,1.4);x.fillRect(.7,-4,.5,1.4);x.restore()})}

/* ---------- dipanggil Dashboard tiap bingkai, konteks x sudah memakai koordinat peta ---------- */
/* air terjun jatuh, buih, riak di kolam dan danau */
function airTerjun(x,t,tm,still){const {x:a,w,y0,y1}=AIR,X=t.x+a,Y=t.y;for(let n=0;n<34;n++){const f=still?(n*.37)%1:(tm*1.6+n*.37)%1,u=(n*17.3)%w,l=4+n%5*2;x.fillStyle=n%3?'rgba(240,252,255,.75)':'rgba(170,215,235,.8)';x.fillRect(X+u+(u-w/2)*.1*f,Y+y0+f*(y1-y0-l),1,l)}
  for(let n=0;n<18;n++){const f=still?n/18:(tm*.9+n/18)%1,s=(n%2?1:-1)*(4+n%6*4)*f;x.fillStyle=`rgba(240,250,255,${(.85*(1-f)).toFixed(2)})`;x.fillRect(X+w/2+s,Y+y1-4-Math.sin(f*3.1)*7,1.5,1.5)}
  const riak=(cx,cy,r,n,k)=>{const f=still?.5:(tm*k+n)%1;x.strokeStyle=`rgba(200,235,250,${(.55*(1-f)).toFixed(2)})`;x.lineWidth=.8;x.beginPath();x.ellipse(t.x+cx,t.y+cy,r*(.3+f),r*(.3+f)*.36,0,0,7);x.stroke()};
  [[AIR.x+AIR.w/2,AIR.y1+4,20],[TX+312,240,14],[TX+190,204,12],[TX+250,200,10],[TX+300,206,10]].forEach(([p,q,r],n)=>riak(p,q,r,n*.31,.35));for(let n=0;n<6;n++)riak(TX+170+(n*53)%150,230+(n*17)%70,10,n*.23,.18)}
/* pintu geser kaca: terbuka saat ada orang mendekat, menutup lagi pelan. [x, y, lebar, tinggi, warna celah] */
const PINTU=[[X(320),251,36,26,'#5b6678'],[X(150),256,27,25,'#5b6678'],[X(499),256,27,25,'#5b6678'],[U(184),178,48,37,'#d8dde2'],[U(140),388,36,14,'#e0d6c4']];
function pintuGeser(x,t,tm,still){const o=t.pintu??=PINTU.map(()=>0),dt=Math.min(.1,Math.max(0,tm-(t.pt??tm)));t.pt=tm;
  PINTU.forEach(([a,b,w,h,k],i)=>{let dekat=0;for(const p of t.ps){const u=p.x-L0-t.x-(a+w/2),v=p.y-t.y-(b+h/2);if(Math.abs(u)<w/2+12&&Math.abs(v)<h/2+22){dekat=1;break}}
    o[i]=still?dekat:o[i]+(dekat-o[i])*Math.min(1,dt*(dekat?7:3));const e=o[i]*o[i]*(3-2*o[i]),X0=t.x+a,Y0=t.y+b,q=w/2*(1-e*.92);
    x.fillStyle='#2c3546';x.fillRect(X0,Y0,w,h);x.fillStyle=k;x.fillRect(X0+1,Y0+1,w-2,h-2);
    for(const [s0,d] of [[X0+1,1],[X0+w-1-q+1,-1]]){const g=x.createLinearGradient(0,Y0,0,Y0+h);g.addColorStop(0,'#86aebd');g.addColorStop(1,'#b3d3dc');x.fillStyle='#51708a';x.fillRect(s0,Y0+.5,q-1,h-1);x.fillStyle=g;x.fillRect(s0+.8,Y0+1.4,q-2.6,h-2.8);
      x.globalAlpha=.5;x.fillStyle='#e6f5f5';x.fillRect(s0+q*.3,Y0+2,1.2,h-4);x.globalAlpha=1;x.fillStyle='#2c3546';x.fillRect(d>0?s0+q-3:s0+1.2,Y0+h*.42,1.2,h*.2)}})}
/* orang di ambang pintu lewat di bawah kusen: dinding di atas pintu digambar ulang di atas badannya. [pintu, tinggi dinding di atasnya] */
const KUSEN=[[0,9],[1,9],[2,9],[3,22]];
function kusen(x,t){const m=Z.peta(2);for(const [i,d] of KUSEN){const [a,b,w,h]=PINTU[i];let ada=0;for(const p of t.ps){const u=p.x-L0-t.x-(a+w/2),v=p.y-t.y;if(Math.abs(u)<w/2+4&&v>b-4&&v<b+h-1){ada=1;break}}
  if(ada)x.drawImage(m,(a-2+L0)*2,(b-d)*2,(w+4)*2,(d+3)*2,t.x+a-2,t.y+b-d,w+4,d+3)}}
/* di bawah orang: riak sungai, air mancur, api, asap */
function bawah(x,t,tm,still,dekat){
  pintuGeser(x,t,tm,still);
  if(dekat)for(let n=0;n<34;n++){const k=Math.sin(tm*1.1+n*2.3);if(k>.2){const b=(n*53.7+tm*5)%640;if(b>98&&b<186||b>298&&b<362||b>488&&b<578)continue;x.fillStyle=`rgba(${n%3?'190,215,255':'255,226,190'},${((k-.2)*.75).toFixed(2)})`;x.fillRect(t.x+L1+736+(n*31)%42,t.y+b,3+n%4*1.5,1)}}
  if(dekat)airTerjun(x,t,tm,still);
  if(!still)for(const a of [176,500])for(let n=0;n<14;n++){const f=(tm*.8+n/14)%1,d=(n%2?1:-1)*(5+n%4*4)*f;x.fillStyle=n%3?'rgba(235,250,255,.85)':'rgba(160,220,245,.85)';x.fillRect(t.x+L1+a+d,t.y+402-Math.sin(f*3.1)*9+f*f*24,1.5,2)}
  APIX.forEach(([a,b],n)=>{const h=still?36:36+4*Math.sin(tm*9+n*2)+2.5*Math.sin(tm*15.7+n),w=still?0:Math.sin(tm*6.3+n)*1.2;x.drawImage(Z.nyala,t.x+a-15+w,t.y+b+2-h,30,h)})}
/* awan lewat di depan bulan: Offline World diberi cahaya bulan tipis, awan yang hanyut melubanginya dan sinar bulan meredup saat tertutup */
const AWAN=[[0,110,1.2],[.36,330,.95],[.7,520,1.1]],AX0=L1+740,AX1=WR+300,AV=18,AK=8,BULANX=[[L1+990,L1+1260,TX+190],[L1+1120,L1+1410,TX+380]];
function awanSprite(){const w=260,h=150,s=kanvas(w,h),x=s.getContext('2d');let r=11;const rnd=()=>(r=(r*9301+49297)%233280)/233280;
  for(let i=0;i<34;i++){const u=rnd()*6.283,d=Math.sqrt(rnd()),a=w/2+Math.cos(u)*d*w*.34,b=h/2+Math.sin(u)*d*h*.26,q=h*(.2+rnd()*.2),g=x.createRadialGradient(a,b,0,a,b,q);g.addColorStop(0,'rgba(0,0,0,.3)');g.addColorStop(1,'rgba(0,0,0,0)');x.fillStyle=g;x.fillRect(a-q,b-q,q*2,q*2)}return s}
const awanDi=(tm,still)=>AWAN.map(([f,y,k],i)=>{const L=AX1-AX0+600,v=AV*(.85+i*.13);return [AX0-300+((still?0:tm*v)+f*L)%L,y+Math.sin(tm*.03+i*2)*16,k]});
let BL=null;function bulanTipis(tm,still){const w=Math.ceil((WR-AX0)/AK),h=H/AK;if(!BL){BL=kanvas(w,h);BL.c=BL.getContext('2d')}const x=BL.c,A=awanDi(tm,still);
  x.globalCompositeOperation='source-over';const g=x.createLinearGradient(0,0,200/AK,0);g.addColorStop(0,'rgba(26,35,58,0)');g.addColorStop(1,'rgba(26,35,58,1)');x.fillStyle=g;x.clearRect(0,0,w,h);x.fillRect(0,0,w,h);
  x.globalCompositeOperation='destination-out';for(const [a,b,k] of A)x.drawImage(Z.awan,(a-AX0-260*k)/AK,(b-150*k)/AK,520*k/AK,300*k/AK);
  return [BL,BULANX.map(l=>l.reduce((m,bx)=>m+Math.max(...A.map(([a,b,k])=>Math.exp(-(((a-bx)/(230*k))**2)))),0)/l.length)]}
/* awan siang: bayangannya hanyut pelan di Online World, dan sinar matahari meredup saat awan lewat di pangkalnya. Memudar sebelum sungai */
const AWANS=[[0,150,1.35],[.55,470,1.15]],SX0=-L0-500,SX1=AX0+200,SINARX=[L1+190,L1+330];
let AWB=null;const awanSiang=(tm,still)=>AWANS.map(([f,y,k],i)=>{const L=SX1-SX0,v=AV*(.8+i*.15);return [SX0+((still?0:tm*v)+f*L)%L,y+Math.sin(tm*.04+i*3)*14,k]});
/* di atas orang: malam, sinar, kabut, kunang-kunang, kupu-kupu, burung terbang */
function atas(x,t,tm,still,dekat,s){const q=(a,k,m)=>{x.globalAlpha=Math.max(0,m);x.drawImage(a,t.x-L0,t.y,WR+L0,H)},w=(a,b)=>still?b:b+a;
  kusen(x,t);
  const S1=awanSiang(tm,still),redup=SINARX.map(bx=>Math.max(...S1.map(([a,b,k])=>Math.exp(-(((a-bx)/(230*k))**2)))));
  if(!AWB){AWB=kanvas(260,150);const g=AWB.getContext('2d');g.drawImage(Z.awan,0,0);g.globalCompositeOperation='source-in';g.fillStyle='rgb(28,38,74)';g.fillRect(0,0,260,150)}
  for(const [a,b,k] of S1){const m=.48*Math.max(0,Math.min(1,(AX0-80-a)/320));if(m>0){x.globalAlpha=m;x.drawImage(AWB,t.x+a-260*k,t.y+b-150*k,520*k,300*k)}}x.globalAlpha=1;
  if(dekat)APIX.forEach(([a,b],n)=>{for(let i=0;i<6;i++){const f=still?i/6:(tm*.13+i/6+n*.17)%1,r=(5+f*9)*2;x.globalAlpha=Math.sin(f*3.14)*.3;x.drawImage(Z.asap,t.x+a+Math.sin(f*5+n+i)*5*f+f*9-r/2,t.y+b-24-f*46-r/2,r,r)}});
  x.globalCompositeOperation='lighter';const [bl,tutup]=bulanTipis(tm,still);x.globalAlpha=1;x.imageSmoothingEnabled=true;x.drawImage(bl,t.x+AX0,t.y,WR-AX0,H);
  q(Z.jendela,0,w(Math.sin(tm*.31)*.14,.82));
  if(dekat){Z.siang.forEach((a,i)=>q(a,0,(1-.7*redup[i])*w(Math.sin(tm*.23+i*2.4)*.32,.66)));Z.bulan.forEach((a,i)=>q(a,0,(1-.85*Math.min(1,tutup[i]))*w(Math.sin(tm*.17+i*2.1)*.12,.75)));
    for(let n=0;n<7;n++){x.globalAlpha=w(Math.sin(tm*.2+n*1.7)*.16,.4);x.drawImage(Z.kabut,t.x+L1+800+(n*173)%(430+L2)+Math.sin(tm*.06+n*2)*46,t.y+50+n*78+Math.sin(tm*.09+n)*8)}
    /* debu halus di dalam cahaya jendela */
    for(let n=0;n<26;n++){const R0=RUANG[n%3].map((v,i)=>i?v:v+L1),a=(n*37.7+tm*(1.1+n%3*.4))%R0[2],b=(n*23.3+tm*(.9+n%4*.35))%R0[3],k=Math.sin(tm*.8+n*2.1)*.5+.5;x.globalAlpha=k*.75*Math.min(1,(R0[3]-b)/30,a/9,(R0[2]-a)/9);x.fillStyle='#ffe9b8';x.fillRect(t.x+R0[0]+a,t.y+R0[1]+b,1.1,1.1)}
    LAMPIX.forEach(([a,b],n)=>{x.globalAlpha=w(Math.sin(tm*1.3+n*2.2)*.2,.62);x.drawImage(Z.lampion,t.x+a-11,t.y+b-11,22,22)});LENTERA.forEach(([a,b],n)=>{x.globalAlpha=w(Math.sin(tm*1.1+n*1.7)*.15,.7);x.drawImage(Z.lampion,t.x+a-14,t.y+b-14,28,28)});
    /* kunang-kunang: sedikit, pelan, menyala bergantian */
    for(let n=0;n<16;n++){const k=Math.max(0,Math.sin(tm*(.55+n%4*.08)+n*1.9)),a=t.x+L1+872+(n*151.3)%(560+L2)+Math.sin(tm*.19+n)*30+Math.sin(tm*.47+n*2.2)*11,b=t.y+64+(n*87.1)%510+Math.cos(tm*.23+n*1.6)*20+Math.sin(tm*.61+n)*7,e=k**1.4;if(e<.03)continue;x.globalAlpha=e;const r=(13+e*5)*s;x.drawImage(Z.kunang,a-r/2,b-r/2,r,r);x.fillStyle='#f6ffc4';x.fillRect(a-.9*s,b-.9*s,1.8*s,1.8*s)}}
  x.globalCompositeOperation='source-over';x.globalAlpha=1;if(dekat){kupu(x,t,tm,s);gambarBurung(x,t,tm,s,true)}}
/* papan nama kayu di atas sungai, berdiri di kedua tepinya; titik (0,0) gambar ada di peta (PAPAN.x, PAPAN.y) */
const PAPAN={x:610,y:-2,w:272,h:114};
function papan(huruf,tanpaTiang){const s=kanvas(PAPAN.w*3,PAPAN.h*3),r=rng(41),K='#24140d',T=136;c=s.getContext('2d');c.scale(3,3);
  if(!tanpaTiang)for(const x of [42,230]){E(x+2,108,11,3.4,'rgba(14,24,24,.45)');B(x-5,2,10,106,'#6a4127',K,1.4);R(x-5,2,3,106,'#94623b');R(x+3,2,2,106,'#4a2b1a');for(let i=0;i<9;i++)R(x-4+r()*6,76+r()*28,1,4+r()*5,'#4a2b1a');P([[x-7,4],[x,-1],[x+7,4]],'#a87245',K,1.2);for(let i=0;i<5;i++)Ln([[x-9+i*4,109],[x-10+i*4.6,104-r()*4]],'#4f8a3c',1.3)}
  // tiga bilah papan, ujungnya tidak rata
  for(const [y,h,a,b,k] of [[9,23,13,260,'#99653a'],[32,23,9,263,'#8d5b33'],[55,22,14,258,'#94613a']]){const p=[[a,y+1],[a+90,y],[b-60,y+.8],[b,y],[b+2.5,y+h*.35],[b-2,y+h*.6],[b+1,y+h],[T,y+h-.6],[a+1,y+h],[a-2.5,y+h*.6],[a+2,y+h*.4]];P(p.map(q=>[q[0]+1.5,q[1]+3]),'rgba(16,10,16,.4)');P(p,k,K,1.8);
    clip(()=>path(p),()=>{R(a-4,y,b-a+9,2,'#c08a55');R(a-4,y+h-2.6,b-a+9,3,'#633d23');for(let i=0;i<34;i++){const X=a+r()*(b-a),Y=y+3+r()*(h-7),l=10+r()*34;Ln([[X,Y],[X+l*.5,Y+r()-.5],[X+l,Y]],pick(r,['#7d4f2c','#ab7646','#744727']),.7)}for(let i=0;i<2;i++){const X=a+26+r()*(b-a-50),Y=y+h/2;E(X,Y,4.2,2.4,null,'#744727',.8);E(X,Y,1.8,1,'#65401f')}})}
  for(const x of [27,245]){B(x-5,13,10,38,'#4b5260','#1b1e27',1.1);R(x-5,13,3,38,'#737d8e');for(const y of [20,43]){E(x,y,2.3,2.3,'#a7b0bf','#1b1e27',.9);R(x-1,y-1.2,1,1,'#e7ebf2')}}
  // matahari di sisi online, bulan di sisi offline
  for(let i=0;i<8;i++){const a=i*.785,u=Math.cos(a),v=Math.sin(a);Ln([[48+u*8.4,32+v*8.4],[48+u*11.6,32+v*11.6]],'#3a1f10',3.2);Ln([[48+u*8.4,32+v*8.4],[48+u*11.6,32+v*11.6]],'#ffc84a',1.7)}E(48,32,6,6,'#ffd35c','#3a1f10',1.3);E(46.6,30.6,2.4,2.2,'#fff0ae');
  c.beginPath();c.arc(222,32,9,.9,5.1);c.quadraticCurveTo(217,32,227.6,39);c.closePath();c.fillStyle='#cfdcff';c.fill();c.strokeStyle='#3a1f10';c.lineWidth=1.3;c.stroke();for(const [x,y] of [[227,28],[231,35]]){R(x-1.5,y-.5,3,1,'#eef3ff');R(x-.5,y-1.5,1,3,'#eef3ff')}
  const tulis=(t,y,f,k,sp,g)=>{c.font=f;c.letterSpacing=sp+'px';c.textAlign='center';c.textBaseline='middle';c.lineJoin='round';c.strokeStyle='#2e180c';c.lineWidth=g;c.strokeText(t,T+sp/2,y+1);c.fillStyle=k;c.fillText(t,T+sp/2,y)};
  const g=c.createLinearGradient(0,18,0,46);g.addColorStop(0,'#fff0b8');g.addColorStop(.5,'#ffd063');g.addColorStop(1,'#e59a34');tulis('LOGROK',33,`800 34px ${huruf}`,g,2,5);tulis('LOG Rekam Operasional Komputer',66.5,`700 15px ${huruf}`,'#fff3d6',0,3);
  // sulur daun di dua sudut
  for(const [x,y,m] of [[14,12,1],[264,79,-1]])for(let i=0;i<24;i++){const t=i/23,X=x+m*t*(m>0?36:24)+(r()-.5)*4,Y=y+Math.sin(t*7)*2.4+(r()-.5)*5,a=r()*6.283,u=Math.cos(a),v=Math.sin(a);P([[X-u*3.2,Y-v*3.2],[X-v*1.6,Y+u*1.6],[X+u*3.2,Y+v*3.2],[X+v*1.6,Y-u*1.6]],pick(r,['#3f8a3a','#5aa544','#2f7034','#7cc052']),'#173d20',.6)}
  return s}
/* gambar diam untuk latar halaman lain */
function latar(){diam=1;const s=gambar(2);diam=0;const o=kanvas(WR+L0,H),x=o.getContext('2d');x.imageSmoothingQuality='high';x.drawImage(s,0,0,WR+L0,H);x.globalCompositeOperation='multiply';x.drawImage(geser(lapisCahaya(),cahayaJalur),0,0,WR+L0,H);x.globalCompositeOperation='lighter';x.drawImage(geser(sinarJendela(),jendelaJalur),0,0,WR+L0,H);return o}
/* dunia diekspor bergeser L0: jalur 0 mulai dari x=0 */
const geserL=f=>(x,...a)=>{x.save();x.translate(L0,0);f(x,...a);x.restore()};
return {W:WR+L0,H,BENDA,API:APIX.map(([a,b])=>[a+L0,b]),PAPAN:{...PAPAN,x:X(PAPAN.x)+L0},papan,gambar,siap,latar,gerak,bawah:geserL(bawah),atas:geserL(atas),burungDarat:geserL((x,t,tm,s)=>gambarBurung(x,t,tm,s,false)),X:x=>X(x)+L0,L0,L1:L1+L0,L2,TX:TX+L0,OW,lewat:(x,y)=>lewat(x-L0,y),TEMPAT:TEMPAT.map(([k,g,p,x,y,a,b,d,st])=>[k,g,p,x+L0,y,a+L0,b,d,st]),AIR:{...AIR,x:AIR.x+L0}}})();
