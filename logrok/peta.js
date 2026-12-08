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
function gambar(S=2,buat=(w,h)=>Object.assign(document.createElement('canvas'),{width:w,height:h})){
  const m=buat(W,H);c=m.getContext('2d',{willReadFrequently:true});path(TANAH);c.fill();c.lineWidth=6;c.stroke();mask=c.getImageData(0,0,W,H).data;
  const cv=buat(W*S,H*S);c=cv.getContext('2d',{willReadFrequently:true});/* digambar CPU: ribuan goresan kecil jauh lebih cepat daripada lewat GPU */c.scale(S,S);rumput();sungai();tanah();pelataran();jembatan();gedung();semakHutan();
  const z=a=>a[0]=='kabel'?Math.max(a[2],a[4])+45:a[2],l=BENDA.map((a,i)=>[z(a),i,a]).sort((a,b)=>a[0]-b[0]||a[1]-b[1]).map(a=>a[2]),g=a=>D[a[0]](...a.slice(1));
  l.filter(a=>a[0]=='hutan').forEach(g);tajuk();l.filter(a=>a[0]!='hutan').forEach(g);
  // serat halus dan warna sedikit diredam, seperti ilustrasi
  const n=buat(192,192),x=n.getContext('2d'),r=rng(99);for(let i=0;i<192*192;i++){const v=r();x.fillStyle=v<.5?`rgba(0,0,0,${(.5-v)*.13})`:`rgba(255,255,240,${(v-.5)*.12})`;x.fillRect(i%192,i/192|0,1,1)}
  c.setTransform(1,0,0,1,0,0);c.globalCompositeOperation='saturation';c.globalAlpha=.05;c.fillStyle='#808080';c.fillRect(0,0,cv.width,cv.height);c.globalCompositeOperation='source-over';c.globalAlpha=1;c.fillStyle=c.createPattern(n,'repeat');c.fillRect(0,0,cv.width,cv.height);return cv}
/* ---------- bahan untuk Dashboard: peta tiga ukuran, siluet benda tinggi, lapisan cahaya ---------- */
const kanvas=(w,h)=>Object.assign(document.createElement('canvas'),{width:w,height:h});
/* setengah lebar dan tinggi benda yang bisa menutupi orang di belakangnya */
const TINGGI={pohon:a=>[(a[4]??34)/2+4,(a[3]??52)+4],pohonB:a=>[a[4]*.6+6,a[3]*1.2],cemara:a=>[(a[4]??40)/2+5,(a[3]??74)+3],lampu:()=>[7,50],warung:()=>[36,73],patung:()=>[10,47],tiang:a=>[4,(a[3]??46)+2]};
const APIP=BENDA.filter(a=>a[0]=='api').map(a=>[a[1],a[2]]),LAMPION=BENDA.filter(a=>a[0]=='kabel').flatMap(a=>bohlam(...a.slice(1))),WARUNG=BENDA.filter(a=>a[0]=='warung').map(a=>[a[1],a[2]]);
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
function sinarLangit(l,k,q){const s=kanvas(W/2|0,H/2),x=s.getContext('2d');x.scale(s.width/W,.5);for(const [a,w,p] of l)berkas(x,a,-10,w,p,p*.5,k,q);return s}
const bulat=(w,h,k,q)=>{const s=kanvas(w,h),x=s.getContext('2d');x.scale(1,h/w);sinarB(x,w/2,w/2,w/2,k,q);return s};
let Z=null;
async function siap(){if(Z)return Z;await new Promise(r=>setTimeout(r,30));const m0=gambar(2),kecil=(s,w,h)=>{const k=kanvas(w,h),x=k.getContext('2d');x.imageSmoothingQuality='high';x.drawImage(s,0,0,w,h);return k},m=kecil(m0,W*2,H*2),m1=kecil(m0,W,H),m2=kecil(m1,W>>1,H>>1);
  polos=1;const tinggi=BENDA.filter(a=>TINGGI[a[0]]).map(a=>{const [u,v]=TINGGI[a[0]](a),x=Math.floor(a[1]-u),y=Math.floor(a[2]-v),w=Math.ceil(u*2),h=Math.ceil(v+4),s=kanvas(w*2,h*2);c=s.getContext('2d');c.scale(2,2);c.translate(-x,-y);D[a[0]](...a.slice(1));c.setTransform(1,0,0,1,0,0);c.globalAlpha=1;c.globalCompositeOperation='source-in';c.drawImage(m,-x*2,-y*2);return {s,x,y,w,h,z:a[2]-3}});polos=0;
  const nyala=kanvas(60,72);c=nyala.getContext('2d');c.scale(2,2);D.nyala(15,34);
  return Z={peta:z=>z>1.05?m:z>.52?m1:m2,tinggi,nyala,cahaya:lapisCahaya(),jendela:sinarJendela(),
    siang:[sinarLangit([[-120,70,620],[190,46,560]],'255,226,160',.2),sinarLangit([[20,40,600],[330,80,600]],'255,226,160',.18)],bulan:[sinarLangit([[850,60,560],[1120,90,600]],'150,180,255',.2),sinarLangit([[980,44,520],[1270,56,480]],'150,180,255',.2)],
    kabut:bulat(300,96,'150,178,225',.3),kunang:bulat(28,28,'190,255,110',.8),lampion:bulat(32,32,'255,214,130',.75),asap:bulat(20,20,'200,208,222',.5),...hewan()}}

/* ---------- kupu-kupu dan burung ---------- */
const BUNGA=[[138,382],[212,382],[234,381],[111,564],[139,566],[213,565],[240,564],[292,489],[98,292],[232,292]];
const HINGGAP=[[150,390],[206,446],[176,474],[322,410],[354,478],[470,446],[528,392],[498,474],[250,526],[430,524],[92,526],[330,566],[590,528],[58,338],[620,338],[352,350]];
function hewan(){const J=[['#8a5f3c','#c9a377','#5c3d28'],['#4f7fb8','#e8d9c2','#335a8c'],['#8f97a6','#c9ced6','#666f80'],['#d9a13a','#f3e0a4','#8a6424']];
  return {burung:J.map(([a,b,d])=>{const kepala=(f,y)=>{f(a,8,y,3,3);f('#16131c',9,y+1);f('#e8973a',11,y+1,2,1)};return {
    diri:spr(15,12,f=>{f(a,3,5,7,3);f(b,5,7,4,2);f(d,3,5,4,2);f(d,1,4,2,2);kepala(f,2);f('#c9853a',6,9,1,1)}),
    patuk:spr(15,12,f=>{f(a,3,5,7,3);f(b,5,7,3,2);f(d,3,5,4,2);f(d,1,3,2,2);f(a,9,6,3,3);f('#16131c',10,7);f('#e8973a',11,9,1,1);f('#c9853a',6,9,1,1)}),
    naik:spr(15,12,f=>{f(a,3,6,7,2);f(b,5,7,4,1);f(d,1,6,2,1);f(d,4,1,3,5);f(a,5,3,3,3);kepala(f,4)}),
    turun:spr(15,12,f=>{f(a,3,5,7,2);f(b,5,6,4,1);f(d,1,5,2,1);f(a,4,6,4,2);f(d,4,8,3,2);kepala(f,3)})}})}}
const acak=(a,b)=>a+Math.random()*(b-a);
function terbang(b,s){b.st=s;b.f=0;b.ax=acak(150,270)*(Math.random()<.7?-1:1);b.ay=-acak(30,120);b.kiri=s=='datang'?b.ax>0:b.ax<0}
function gerak(t,dt){const L=t.burung??=[0,1,2,3].map(i=>{const [x,y]=HINGGAP[(i*5+3)%16];return {i,st:i<2?'tanah':'jauh',t:acak(5,20),x,y,f:0,h:1,kiri:i%2}});
  for(const b of L){b.t-=dt;if(b.st=='jauh'){if(b.t<0){const l=HINGGAP.filter(q=>!L.some(o=>o!=b&&Math.hypot(o.x-q[0],o.y-q[1])<30)&&![...t.ps].some(p=>Math.hypot(p.x-t.x-q[0],p.y-t.y-q[1])<34));if(l.length){[b.x,b.y]=l[Math.random()*l.length|0];terbang(b,'datang')}else b.t=3}}
    else if(b.st!='tanah'){b.f+=dt/3.4;if(b.f>=1){b.f=0;b.h=1;const d=b.st=='datang';b.st=d?'tanah':'jauh';b.t=d?acak(14,34):acak(8,26)}}
    /* melompat kecil dan mematuk; terbang kalau ada yang lewat dekat */
    else{let dekat=false;for(const p of t.ps)if(p.path&&Math.hypot(p.x-t.x-b.x,p.y-t.y-b.y)<24){dekat=true;break}if(b.t<0||dekat){terbang(b,'pergi');continue}if((b.h-=dt)<0){b.h=acak(.5,2.2);b.p=Math.random()<.5;if(!b.p){const a=acak(-7,7);b.kiri=a<0;b.x+=a;b.y+=acak(-2,2);b.l=.22}}if(b.l>0)b.l-=dt}}}
function gambarBurung(x,t,tm,s,udara){for(const b of t.burung||[]){const S=Z.burung[b.i%4];if(b.st=='jauh'||(b.st!='tanah')!=udara)continue;let X=b.x,Y=b.y,al=0,g=S.diri,op=1;if(udara){const q=b.st=='datang'?1-b.f:b.f,e=q*q*(3-2*q)*.4+q*q*.6;X+=b.ax*e;Y+=b.ay*e*.4;al=96*e+(q>.03?3:0);g=Math.sin(tm*(q>.6?17:24)+b.i)>0?S.naik:S.turun;op=Math.min(1,(1-q)*5)}else{if(b.l>0)al=Math.sin(b.l/.22*3.14)*3;else if(b.p&&b.h%.5>.22)g=S.patuk}
    X+=t.x;Y+=t.y;x.globalAlpha=op*(udara?.16:.28);x.fillStyle='#1a1426';x.beginPath();x.ellipse(X,Y,4.5*s,1.5*s,0,0,7);x.fill();x.globalAlpha=op;x.save();x.translate(X,Y-al);x.scale(b.kiri?-s:s,s);x.drawImage(g,-7,-10);x.restore()}x.globalAlpha=1}
const KUPU=[['#f08a2c','#ffd08a'],['#f4f1ff','#c9d2ff'],['#5aa7ee','#bfe3ff'],['#ffd24a','#fff0ae'],['#e878a8','#ffd0e2'],['#f4f1ff','#ffe6a0']];
function kupu(x,t,tm,s){KUPU.forEach(([k,k2],n)=>{const u=tm/8.5+n*1.37,i=Math.floor(u),f=u-i,h=j=>{const q=BUNGA[(n*3+j*7+(j*j)%5)%10];return [n%2?M(q[0]):q[0],q[1]]},A=h(i),B=h(i+1),g=Math.max(0,(f-.5)*2),e=g*g*(3-2*g),di=g==0,o=di?.25:1,X=t.x+A[0]+(B[0]-A[0])*e+Math.sin(tm*1.9+n*2)*(di?2:9),Y=t.y+A[1]+(B[1]-A[1])*e+Math.sin(tm*2.7+n)*(di?1:6)-Math.sin(g*3.14)*22,w=1.1+Math.abs(Math.sin(tm*(di?2.2:13)+n))*3.1;
  x.fillStyle='rgba(26,20,38,.2)';x.fillRect(X-2*s,Y+(6+Math.sin(g*3.14)*18)*s,4*s,1.2*s);x.save();x.translate(X,Y);x.scale(s,s);const sayap=(d,k)=>{x.fillStyle=k;x.beginPath();for(const m of [-1,1]){x.moveTo(0,-1-d);x.lineTo(m*(w*.75+d),-4.4-d);x.lineTo(m*(w*1.25+d),-3.2-d);x.lineTo(m*(w*1.1+d),-.3);x.lineTo(m*(w*.95+d),1.1);x.lineTo(m*(w*.6+d*.6),3.4+d);x.lineTo(0,1.2+d)}x.fill()};sayap(.75,'#3a2530');sayap(0,k);x.fillStyle=k2;for(const m of [-1,1])x.fillRect(m*w*.72-.5,-2.6,1,1.3);x.fillStyle='#2a1a22';x.fillRect(-.45,-2.6,.9,5);x.fillRect(-1.2,-4,.5,1.4);x.fillRect(.7,-4,.5,1.4);x.restore()})}

/* ---------- dipanggil Dashboard tiap bingkai, konteks x sudah memakai koordinat peta ---------- */
/* di bawah orang: riak sungai, air mancur, api, asap */
function bawah(x,t,tm,still,dekat){
  if(dekat)for(let n=0;n<34;n++){const k=Math.sin(tm*1.1+n*2.3);if(k>.2){const b=(n*53.7+tm*5)%640;if(b>98&&b<186||b>298&&b<362||b>488&&b<578)continue;x.fillStyle=`rgba(${n%3?'190,215,255':'255,226,190'},${((k-.2)*.75).toFixed(2)})`;x.fillRect(t.x+736+(n*31)%42,t.y+b,3+n%4*1.5,1)}}
  if(!still)for(const a of [176,500])for(let n=0;n<14;n++){const f=(tm*.8+n/14)%1,d=(n%2?1:-1)*(5+n%4*4)*f;x.fillStyle=n%3?'rgba(235,250,255,.85)':'rgba(160,220,245,.85)';x.fillRect(t.x+a+d,t.y+402-Math.sin(f*3.1)*9+f*f*24,1.5,2)}
  APIP.forEach(([a,b],n)=>{const h=still?36:36+4*Math.sin(tm*9+n*2)+2.5*Math.sin(tm*15.7+n),w=still?0:Math.sin(tm*6.3+n)*1.2;x.drawImage(Z.nyala,t.x+a-15+w,t.y+b+2-h,30,h)})}
/* di atas orang: malam, sinar, kabut, kunang-kunang, kupu-kupu, burung terbang */
function atas(x,t,tm,still,dekat,s){const q=(a,k,m)=>{x.globalAlpha=Math.max(0,m);x.drawImage(a,t.x,t.y,W,H)},w=(a,b)=>still?b:b+a;
  if(dekat)APIP.forEach(([a,b],n)=>{for(let i=0;i<6;i++){const f=still?i/6:(tm*.13+i/6+n*.17)%1,r=(5+f*9)*2;x.globalAlpha=Math.sin(f*3.14)*.3;x.drawImage(Z.asap,t.x+a+Math.sin(f*5+n+i)*5*f+f*9-r/2,t.y+b-24-f*46-r/2,r,r)}});
  x.globalCompositeOperation='lighter';
  q(Z.jendela,0,w(Math.sin(tm*.31)*.14,.82));
  if(dekat){Z.siang.forEach((a,i)=>q(a,0,w(Math.sin(tm*.23+i*2.4)*.32,.66)));Z.bulan.forEach((a,i)=>q(a,0,w(Math.sin(tm*.17+i*2.1)*.3,.6)));
    for(let n=0;n<7;n++){x.globalAlpha=w(Math.sin(tm*.2+n*1.7)*.16,.4);x.drawImage(Z.kabut,t.x+800+(n*173)%430+Math.sin(tm*.06+n*2)*46,t.y+50+n*78+Math.sin(tm*.09+n)*8)}
    /* debu halus di dalam cahaya jendela */
    for(let n=0;n<26;n++){const R0=RUANG[n%3],a=(n*37.7+tm*(1.1+n%3*.4))%R0[2],b=(n*23.3+tm*(.9+n%4*.35))%R0[3],k=Math.sin(tm*.8+n*2.1)*.5+.5;x.globalAlpha=k*.75*Math.min(1,(R0[3]-b)/30,a/9,(R0[2]-a)/9);x.fillStyle='#ffe9b8';x.fillRect(t.x+R0[0]+a,t.y+R0[1]+b,1.1,1.1)}
    LAMPION.forEach(([a,b],n)=>{x.globalAlpha=w(Math.sin(tm*1.3+n*2.2)*.2,.62);x.drawImage(Z.lampion,t.x+a-11,t.y+b-11,22,22)});
    /* kunang-kunang: sedikit, pelan, menyala bergantian */
    for(let n=0;n<16;n++){const k=Math.max(0,Math.sin(tm*(.55+n%4*.08)+n*1.9)),a=t.x+872+(n*151.3)%560+Math.sin(tm*.19+n)*30+Math.sin(tm*.47+n*2.2)*11,b=t.y+64+(n*87.1)%510+Math.cos(tm*.23+n*1.6)*20+Math.sin(tm*.61+n)*7,e=k**1.4;if(e<.03)continue;x.globalAlpha=e;const r=(13+e*5)*s;x.drawImage(Z.kunang,a-r/2,b-r/2,r,r);x.fillStyle='#f6ffc4';x.fillRect(a-.9*s,b-.9*s,1.8*s,1.8*s)}}
  x.globalCompositeOperation='source-over';x.globalAlpha=1;if(dekat){kupu(x,t,tm,s);gambarBurung(x,t,tm,s,true)}}
/* papan nama kayu di atas sungai, berdiri di kedua tepinya; titik (0,0) gambar ada di peta (PAPAN.x, PAPAN.y) */
const PAPAN={x:610,y:-2,w:272,h:114};
function papan(huruf){const s=kanvas(PAPAN.w*3,PAPAN.h*3),r=rng(41),K='#24140d',T=136;c=s.getContext('2d');c.scale(3,3);
  for(const x of [42,230]){E(x+2,108,11,3.4,'rgba(14,24,24,.45)');B(x-5,2,10,106,'#6a4127',K,1.4);R(x-5,2,3,106,'#94623b');R(x+3,2,2,106,'#4a2b1a');for(let i=0;i<9;i++)R(x-4+r()*6,76+r()*28,1,4+r()*5,'#4a2b1a');P([[x-7,4],[x,-1],[x+7,4]],'#a87245',K,1.2);for(let i=0;i<5;i++)Ln([[x-9+i*4,109],[x-10+i*4.6,104-r()*4]],'#4f8a3c',1.3)}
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
function latar(){diam=1;const s=gambar(2);diam=0;const o=kanvas(W,H),x=o.getContext('2d');x.imageSmoothingQuality='high';x.drawImage(s,0,0,W,H);x.globalCompositeOperation='multiply';x.drawImage(lapisCahaya(),0,0,W,H);x.globalCompositeOperation='lighter';x.drawImage(sinarJendela(),0,0,W,H);return o}
return {W,H,BENDA,API:APIP,PAPAN,papan,gambar,siap,latar,gerak,bawah,atas,burungDarat:(x,t,tm,s)=>gambarBurung(x,t,tm,s,false)}})();
