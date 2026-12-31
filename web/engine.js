const groups=DATA.groups, codes=groups.flatMap(g=>Object.keys(g[2])),indices=groups.map(g=>g[1]);
const sum=a=>a.reduce((s,v)=>s+v,0);
const pad=n=>String(n).padStart(2,'0');
const stamp=i=>{let t=i+(i>120?660:570);return pad(Math.floor(t/60))+':'+pad(t%60)};
const times=Array.from({length:241},(_,i)=>stamp(i));
function cnTime(now=Date.now()){const s=new Date(now+8*3600000).toISOString();return [s.slice(0,10),s.slice(11,16)]}
// 交易日期按北京时间给出。用 UTC 读取日历上的星期，不随浏览器时区偏移。
function weekday(iso){
 const day=new Date(iso+'T00:00:00Z').getUTCDay();
 return Number.isNaN(day)?'':'周'+'日一二三四五六'[day];
}
function dateLabel(value,reference=''){
 if(!value)return '—';
 const match=/^((?:\d{4}-)?\d{2}-\d{2})(.*)$/.exec(value);
 if(!match)return value;
 const [,stamp,rest]=match;
 let iso=stamp;
 if(stamp.length===5){
  // 服务的上次检查时间仅含月日，元旦前的检查可能属于上一年。
  const today=reference.slice(0,10)||cnTime()[0];
  const year=Number(today.slice(0,4))-(stamp>today.slice(5)?1:0);
  iso=year+'-'+stamp;
 }
 const label=weekday(iso);
 return label?stamp+'（'+label+'）'+rest:value;
}
function npoints(day){return day.f['588080'][0].length}
const historyDays=()=>Object.keys(DATA.days).filter(d=>npoints(DATA.days[d])===241).sort();
const datesList=()=>Object.keys(DATA.days).sort().filter((_,i)=>i>=20);
const scores=new Map();
function calc(date){
 if(scores.has(date))return scores.get(date);
 const days=historyDays().filter(d=>d<date).slice(-20), day=DATA.days[date],n=npoints(day);
 const result={};
 for(const c of codes){
   const vols=day.f[c][0], acc=new Float64Array(242),sqr=new Float64Array(242),count=new Int32Array(242);
   for(const d of days){
     const v=DATA.days[d].f[c][0];
     for(let i=0;i<=240;i++)if(v[i]>0){
       const x=Math.log(v[i]); acc[i+1]+=x;sqr[i+1]+=x*x;count[i+1]++;
     }
   }
   for(let i=1;i<=241;i++){acc[i]+=acc[i-1];sqr[i]+=sqr[i-1];count[i]+=count[i-1]}
   result[c]=Array.from({length:n},(_,i)=>{
     if(i<5||i>=236||vols[i]<=0||days.length<20)return null;
     const l=Math.max(i>120?121:0,i-5),r=Math.min(i>120?241:121,i+6),m=count[r]-count[l];
     if(m<30)return null;
     const mu=(acc[r]-acc[l])/m,sd=Math.sqrt((sqr[r]-sqr[l]-m*mu*mu)/(m-1));
     return sd>1e-9?(Math.log(vols[i])-mu)/sd:null;
   });
 }
 scores.set(date,result);return result;
}
function monitor(date,g,cut,z){
 const [,id,names]=g, list=Object.keys(names), day=DATA.days[date], stats=calc(date), events=[],amounts=[], points=day.i[id][1].slice(0,cut+1);
 for(let i=0;i<points.length;i++){
   amounts.push(sum(list.map(c=>day.f[c][1][i]))/1e8);
   const hits=list.filter(c=>stats[c][i]!=null&&stats[c][i]>=z).sort((a,b)=>stats[b][i]-stats[a][i]);
   if(hits.length)events.push({i,c:hits[0],hits,z:stats[hits[0]][i]});
 }
 const last=events.at(-1);
 const dt=last?(+times[cut].slice(0,2)-times[last.i].slice(0,2))*60+(+times[cut].slice(3)-times[last.i].slice(3)):Infinity;
 return {amounts,points,events,last,lit:dt>=0&&dt<5,prev:day.i[id][0],list};
}
const flowDates=()=>DATA.flowDates??[...new Set([...Object.keys(DATA.days),...Object.keys(DATA.daily)])].sort();
function productFlow(c,date,prev){
 const info=DATA.daily[date]?.[c],pre=DATA.daily[prev]?.[c],nav=info?.[1],total=info?.[0];
 const delta=total>0&&pre?.[0]>0?(total-pre[0])/1e4:null;
 return {c,nav,total,delta,cash:delta!==null&&nav>0?delta*nav:null};
}
function flow(date,g){
 const a=flowDates(),prev=a[a.indexOf(date)-1];
 const rows=Object.keys(g[2]).map(c=>productFlow(c,date,prev));
 const value=rows.every(x=>x.cash!==null)?sum(rows.map(x=>x.cash)):null;
 return {date,rows,value,close:npoints(DATA.days[date])===241?DATA.days[date].i[g[1]][1][240]:null};
}
// 先从完整日历取前一笔记录，再按区间累加。缺失时不跨日推算。
function rangeFlows(dates,start,end,indexId=''){
 const first=dates.indexOf(start),last=dates.indexOf(end);
 if(first<0||last<first)throw new RangeError('请选择有效的起止日期');
 const selected=indexId?groups.filter(group=>group[1]===indexId):groups;
 const rows=selected.flatMap(group=>Object.keys(group[2]).map(c=>{
  let amount=0,count=0;
  for(let i=Math.max(1,first);i<=last;i++){
   const {cash}=productFlow(c,dates[i],dates[i-1]);
   if(cash===null)continue;
   amount+=cash;
   count++;
  }
  return {c,group,count,cash:count?amount:null};
 }));
 rows.sort((a,b)=>(b.cash??-Infinity)-(a.cash??-Infinity));
 return {rows,days:last-first+1,baseline:first===0};
}
function tail(z){
 const v=1/(1+.2316419*z);
 return Math.exp(-z*z/2)/Math.sqrt(2*Math.PI)*v*(.31938153+v*(-.356563782+v*(1.781477937+v*(-1.821255978+v*1.330274429))));
}
