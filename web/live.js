function notice(msg=''){$('notice').hidden=!msg;set('notice',msg)}
async function pull(){
 const queue=[...codes,...indices], fresh={},[today,hm]=cnTime();
 async function worker(){
  while(queue.length){
   const c=queue.shift(),id=c.length===6?(c[0]==='1'?'sz':'sh')+c:c;
   const ctrl=new AbortController(),timer=setTimeout(()=>ctrl.abort(),9500);
   try{
    const res=await fetch('https://web.ifzq.gtimg.cn/appstock/app/day/query?code='+id,{cache:'no-store',credentials:'omit',referrerPolicy:'no-referrer',signal:ctrl.signal});
    if(!res.ok)throw Error();
    const packet=(await res.json()).data[id];
    for(const r of packet.data){
     if(!/^\d{8}$/.test(r.date)||!(+r.prec>0))continue;
     const d=r.date.slice(0,4)+'-'+r.date.slice(4,6)+'-'+r.date.slice(6);
     if(d>today)continue;
     const item=fresh[d]??={src:'腾讯',f:{},i:{}}, v=[],a=[],p=[];
     let lastV=0,lastA=0;
     for(const row of r.data){
      const [t,px,vol,amt]=row.split(' '),ts=t.slice(0,2)+':'+t.slice(2),j=times.indexOf(ts);
      if(j<0)continue;
      if(j!==p.length||d===today&&ts>hm)break;
      const volume=Math.round(+vol*100),amount=Math.round(+amt);
      if(!(Number.isFinite(+px)&&+px>0)||codes.includes(c)&&!(Number.isFinite(volume)&&volume>=lastV&&Number.isFinite(amount)&&amount>=lastA))break;
      v.push(volume-lastV);a.push(amount-lastA);p.push(+px);lastV=volume;lastA=amount;
     }
     if(codes.includes(c))item.f[c]=[v,a];else item.i[c]=[+r.prec,p];
    }
   }catch{queue.length=0;throw Error('未能完整取得腾讯分时，已保留原数据。可稍后重试或使用配套脚本更新。')}
   finally{clearTimeout(timer)}
  }
 }
 await Promise.all(Array.from({length:4},worker));
 const good={};
 for(const [d,r] of Object.entries(fresh)){
  if(Object.keys(r.i).length!==7||Object.keys(r.f).length!==12)continue;
  const n=Math.min(...codes.map(c=>r.f[c][0].length),...indices.map(c=>r.i[c][1].length));
  if(!n||(n<241&&d!==today)||DATA.days[d]&&n<npoints(DATA.days[d]))continue;
  for(const [v,a] of Object.values(r.f))v.length=a.length=n;
  for(const [,p] of Object.values(r.i))p.length=n;
  good[d]=r;
 }
 if(!Object.keys(good).length)throw Error('没有可对齐的分钟数据，已保留原数据。');
 return good;
}
async function refresh(){
 if(busy)return;
 busy=true;$('refresh').disabled=true;set('refreshLabel','更新中…');stop();
 const from=date,oldCut=cut;
 try{
  const good=await pull();
  if(date!==from||oldCut!==cut||playing)return;
  const latest=Object.keys(good).sort().at(-1);
  if(latest<datesList().at(-1))throw Error('行情源比当前数据旧，已保留原数据。');
  for(const [d,item] of Object.entries(good)){
   if(DATA.days[d]?.src==='Tushare'&&npoints(DATA.days[d])===241)continue;
   DATA.days[d]=item;
  }
  scores.clear();date=latest;cut=max();realtime=true;
  const hist=historyDays().filter(d=>d<date);
  let gaps=hist.slice(-20).concat(date).some((d,i,a)=>i>0&&Date.parse(d)-Date.parse(a[i-1])>4*864e5);
  const [today,hm]=cnTime();
  notice(gaps?'历史基线可能不连续。请用配套 Python 脚本补齐历史，再参考预警。':date!==today?'行情源最近交易日为 '+dateLabel(date)+'，当前展示该日数据。':(hm>='09:35'&&hm<'11:31'||hm>='13:05'&&hm<'15:05')&&Date.parse(date+'T'+hm)-Date.parse(date+'T'+times[cut])>4*60000?'分时行情可能延迟，请核对图上时间。':'');
  refreshRange();updateDates();render();
 }catch(e){notice(e.message)}finally{busy=false;$('refresh').disabled=false;set('refreshLabel','更新分时')}
}
$('refresh').onclick=refresh;
$('auto').onchange=()=>{if($('auto').checked){$('settings').close();refresh()}else renderMinutes()};
setInterval(()=>{
 if(realtime)showCards();
 if(!$('auto').checked||busy)return;
 const [today,t]=cnTime(),w=new Date(today).getUTCDay();
 if(w>=1&&w<=5&&(t>='09:30'&&t<='11:32'||t>='13:00'&&t<='15:03'))refresh();
},60000);
refreshRange();updateDates();render();
