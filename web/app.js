const $=id=>document.getElementById(id), fmt=(v,n=2)=>v==null?'—':v.toLocaleString('zh-CN',{minimumFractionDigits:n,maximumFractionDigits:n}), signed=v=>v==null?'—':(v>0?'+':'')+fmt(v),tone=v=>v>0?'up':v<0?'down':'';
const red='#b0432f',green='#32765f',gold='#df8732',ink='#465064';
let group=4,date=historyDays().at(-1),cut=240,z=3,playing=null,realtime=false,chart,flowChart,tracked,flows,busy=false;
const g=()=>groups[group], day=()=>DATA.days[date], max=()=>npoints(day())-1, name=(c,grp=g())=>grp[0].replace('创业板指','创业板')+'ETF'+grp[2][c];
try{let saved=localStorage.getItem('broad-etf-z');if([...$('z').options].some(opt=>opt.value===saved))z=+saved}catch{}
$('z').value=String(z);
const set=(id,value)=>$(id).textContent=value;
const pointName=(i)=>i===120?'11:30 / 13:00':times[i];
const follow=()=>{
 let [today,hm]=cnTime();
 return realtime&&today===date&&cut===max()&&hm>=times[cut];
};
function drawChart(canvas,intra,labels,bar,line,other){
 const colors=intra?bar.map((_,i)=>other.mark.has(i)?red:ink):bar.map(v=>v>=0?red:green);
 const nums=line.filter(x=>x!=null);if(intra)nums.push(other.prev);
 const lo=Math.min(...nums),hi=Math.max(...nums),padY=Math.max(1,(hi-lo)*.08);
 const cross={id:'verticalLine',afterDatasetsDraw(ch){
  const {ctx,chartArea:a,scales:s}=ch;
  ctx.save();
  if(intra){
   let best=other.events.reduce((b,x)=>!b||x.z>b.z?x:b,null);
   for(const hit of other.events){
     const x=s.x.getPixelForValue(hit.i),y=s.y.getPixelForValue(bar[hit.i]),big=hit===best,r=big?8:3.6,py=Math.max(a.top+r,y-r-3);
     ctx.beginPath();ctx.arc(x,py,r,0,Math.PI*2);ctx.fillStyle=red;ctx.fill();ctx.lineWidth=1.5;ctx.strokeStyle='white';ctx.stroke();
     if(big){ctx.fillStyle='white';ctx.font='bold 12px system-ui';ctx.textAlign='center';ctx.textBaseline='middle';ctx.fillText('!',x,py+.5)}
   }
  }
  const item=ch.tooltip?.getActiveElements()[0];
  if(item){
   const px=s.x.getPixelForValue(item.index);
   ctx.beginPath();ctx.strokeStyle='#655d5190';ctx.setLineDash([3,3]);ctx.moveTo(px,a.top);ctx.lineTo(px,a.bottom);ctx.stroke()
  }
  ctx.restore();
 }};
 const datasets=[
 {type:'bar',data:bar,backgroundColor:colors,hoverBackgroundColor:colors,order:3,categoryPercentage:intra?1:.86,barPercentage:intra?.9:.8,borderWidth:0,inflateAmount:intra?0:'auto',maxBarThickness:intra?7:40},
 {type:'line',data:line,yAxisID:'y2',borderColor:gold,pointRadius:0,pointHoverRadius:3,pointBackgroundColor:gold,borderWidth:1.8,order:1,tension:intra?.06:0}];
 if(intra)datasets.push({type:'line',data:labels.map(()=>other.prev),borderWidth:1.2,pointRadius:0,pointHoverRadius:0,borderColor:'#a3a097',borderDash:[4,4],order:2,yAxisID:'y2'});
 const existing=intra?chart:flowChart;
 const right={min:Math.floor(lo-padY),max:Math.ceil(hi+padY)};
 const yMax=intra?Math.max(.1,...bar)*1.11:undefined;
 const tip={filter:item=>item.datasetIndex===0,backgroundColor:'#202939f7',displayColors:false,cornerRadius:7,padding:12,titleFont:{size:13},bodyFont:{size:12},bodySpacing:5,callbacks:{
  title:items=>items.length?(intra?dateLabel(date)+'  '+times[items[0].dataIndex]:dateLabel(flows[items[0].dataIndex].date)):'',
  label:item=>{
   const i=item.dataIndex;
   if(intra){
    const lines=['合计成交额   '+fmt(bar[i]*1e4)+' 万元',g()[0]+'   '+fmt(line[i])+' 点'];
    for(const c of other.list){
     const q=calc(date)[c][i];
     lines.push(name(c)+'   '+fmt(day().f[c][0][i]/1e4)+' 万份'+(q===null?'':'   Z '+fmt(q)+(q>=z?'  !':'')));
    }
    return lines;
   }
   return ['净申赎   '+signed(bar[i])+' 亿元',g()[0]+'收盘   '+fmt(line[i])+' 点',...flows[i].rows.map(r=>name(r.c)+'   '+signed(r.cash)+' 亿')];
  }
 }};
 if(existing)existing.destroy();
 const gridColor='#e7e6e2';
 return new Chart($(canvas),{data:{labels,datasets},plugins:[cross],options:{
  animation:false,responsive:true,maintainAspectRatio:false,normalized:false,interaction:{mode:'index',intersect:false,axis:'x'},
  layout:{padding:{top:7}},plugins:{legend:{display:false},tooltip:tip},
  onClick:(e,items,ch)=>{
   const i=ch.scales.x.getValueForPixel(e.x);
   if(intra){
    const m=other.events.find(x=>x.i===i)??other.events.find(x=>Math.abs(x.i-i)<=1);
    if(m)seek(m.i);
   }else if(flows[i]&&datesList().includes(flows[i].date)){chooseDate(flows[i].date)}
  },
  scales:{
   x:{type:'category',offset:true,border:{color:'#d6d5d1'},grid:{display:false},ticks:{autoSkip:false,maxRotation:0,minRotation:0,padding:5,
    callback:function(v){
     const narrow=this.chart.width<620;
     if(intra)return (narrow?[0,60,120,180,240]:[0,30,60,90,120,150,180,210,240]).includes(v)?pointName(v):'';
     const stride=Math.max(narrow?7:3,Math.ceil(labels.length*48/Math.max(1,this.chart.width-105)));
     return (labels.length-1-v)%stride===0?[labels[v].slice(5),weekday(labels[v])]:''
    }}},
   y:{type:'linear',position:'left',beginAtZero:true,suggestedMax:yMax,grace:intra?0:'5%',grid:{color:ctx=>ctx.tick.value===0?'#c2c0b9':gridColor,drawTicks:false},border:{display:false,dash:[3,3]},ticks:{maxTicksLimit:7,padding:7}},
   y2:{axis:'y',type:'linear',position:'right',...right,grid:{display:false},border:{display:false},ticks:{maxTicksLimit:7,padding:7,callback:v=>fmt(v,Number.isInteger(v)?0:1)}}
  }
 }});
}
Chart.defaults.font.family='-apple-system,BlinkMacSystemFont,"PingFang SC",sans-serif';Chart.defaults.font.size=11.5;Chart.defaults.color='#767875';
function updateDates(){
 $('date').innerHTML=datesList().reverse().map(d=>'<option value="'+d+'">'+dateLabel(d)+(npoints(DATA.days[d])<241?' · 盘中':'')+'</option>').join('');
 $('date').value=date;
}
function showCards(){
 const nav=$('cards');
 let latestAlert=-1;
 if(!nav.children.length)groups.forEach(([label,id,funds],i)=>{
  let btn=document.createElement('button');btn.className='card';btn.title=Object.entries(funds).map(([c,n])=>c+' '+n).join(' / ');
  btn.innerHTML='<b>'+label+'</b><span class="status"><span class="badge"></span><span class="count"></span></span>';
  btn.onclick=()=>{group=i;render()};nav.append(btn)
 });
 groups.forEach((grp,i)=>{
  const m=monitor(date,grp,cut,z),btn=nav.children[i],n=m.events.length;
  if(i===group)tracked=m;
  let lit=m.lit;
  if(follow()&&lit)lit=Date.parse(date+'T'+cnTime()[1]+':00+08:00')-Date.parse(date+'T'+times[m.last.i]+':00+08:00')<300000;
  if(lit)latestAlert=Math.max(latestAlert,m.last.i);
  btn.setAttribute('aria-pressed',String(i===group));btn.classList.toggle('alarm',lit);
  btn.querySelector('.badge').textContent=lit?'放量异动':'当前未触发';
  btn.querySelector('.count').textContent=n?n+' 次':'';
 });
 alertSound.observe(follow()&&!playing,date,cut,latestAlert,z);
}
function renderMinutes(){
 cut=Math.min(cut,max());showCards();
 const m=tracked,k=g()[0],last=m.last,src=day().src;
 $('position').max=max();$('position').value=cut;$('position').style.setProperty('--done',cut/Math.max(max(),1)*100+'%');
 $('position').setAttribute('aria-valuetext',times[cut]);set('clock',times[cut]);
 $('play').innerHTML=playing?'Ⅱ　暂停':'<svg viewBox="0 0 24 24" style="fill:currentColor"><path d="m7 4 12 8-12 8z"/></svg>回放';
 set('mtitle',k+' · 分钟级监测');set('mmeta',dateLabel(date)+' '+times[cut]+' · '+(playing||cut<max()?'逐分钟回放':follow()?(cut===240?'收盘行情':'分时更新'):max()<240?'盘中快照':'历史回放')+($('auto').checked?' · 自动更新':''));
 set('iname',k);set('iunit',k+'（点）');set('yclose','昨收 '+fmt(m.prev)+' 点');
 set('aunit',(src==='新浪'?'估算':'')+'成交额（亿元）');
 chart=drawChart('minute',true,times,m.amounts,m.points,{...m,mark:new Set(m.events.map(e=>e.i))});
 $('detail').hidden=!last;
 set('summary',last?'当日 '+m.events.length+' 个异动分钟　·　最近 '+times[last.i]+' '+name(last.c)+'　'+fmt(day().f[last.c][0][last.i]/1e4)+' 万份　·　模型上尾 '+(tail(last.z)*100<.0001?'≤0.0001%':fmt(tail(last.z)*100,4)+'%'):'截至 '+times[cut]+'，该组暂无放量异动');
 $('summary').className=last?'':'muted';
 set('source',src==='新浪'?'新浪财经历史分时 · 成交额按分钟末价 × 成交量估算':src==='腾讯'?'腾讯财经分时 · 成交额按累计值差分':'Tushare 分钟行情 · 成交额');
 set('limits','前 20 日同刻 ±5 分钟　·　Z ≥ '+z.toFixed(z===3.09?2:1));
 $('events').hidden=!last||$('detail').getAttribute('aria-expanded')!=='true';
 if(!$('events').hidden)$('events').innerHTML='<table><thead><tr><th>定位</th><th>触发产品</th><th>成交量（万份）</th><th>Z 分数</th><th>成交额（万元）</th></tr></thead><tbody>'+[...m.events].reverse().flatMap(e=>e.hits.map(c=>'<tr><td><button class="plain up" data-seek="'+e.i+'">'+times[e.i]+' ↗</button></td><td>'+name(c)+'</td><td>'+fmt(day().f[c][0][e.i]/1e4)+'</td><td>'+fmt(calc(date)[c][e.i])+'</td><td>'+fmt(day().f[c][1][e.i]/1e4)+'</td></tr>')).join('')+'</tbody></table>';
}
function renderFlows(){
 const label=g()[0],cur=flow(date,g());
 flows=historyDays().filter(d=>d<=date&&flow(d,g()).value!==null).slice(-30).map(d=>flow(d,g()));
 set('ftitle',label+' · 日度净流入 / 流出');set('fmeta',dateLabel(date)+(cur.value===null?' 份额或净值待披露'+(flows.length?'，图示截至 '+dateLabel(flows.at(-1).date):''):'　·　盘后复核'));
 set('cash',cur.value===null?'待披露':signed(cur.value));$('cash').className='money '+tone(cur.value);
 set('findex',label+'收盘');set('fiunit',label+'（点）');
 if(flows.length)flowChart=drawChart('net',false,flows.map(r=>r.date),flows.map(r=>r.value),flows.map(r=>r.close));
 else if(flowChart){flowChart.destroy();flowChart=null}
 $('net').parentElement.hidden=!flows.length;
 set('fsource',(DATA.source==='Tushare'?'Tushare 份额与净值':'沪深交易所份额 · 天天基金净值')+'　|　'+flows.length+' 个已披露交易日');
 const detail=cur.value===null&&cur.rows.every(x=>x.cash===null)&&flows.length?flows.at(-1):cur;
 $('products').innerHTML='<table><thead><tr><th>产品明细'+(detail.date!==date?' · '+dateLabel(detail.date).slice(5):'')+'</th><th>基金份额（亿份）</th><th>份额变化（亿份）</th><th>单位净值（元）</th><th>净申赎（亿元）</th></tr></thead><tbody>'+detail.rows.map(r=>'<tr><td>'+name(r.c)+'<small>'+r.c+'</small></td><td>'+fmt(r.total==null?null:r.total/1e4)+'</td><td class="'+tone(r.delta)+'">'+signed(r.delta)+'</td><td>'+fmt(r.nav,4)+'</td><td class="'+tone(r.cash)+'"><b>'+signed(r.cash)+'</b></td></tr>').join('')+'</tbody></table>';
}
function render(){renderMinutes();renderFlows()}
function stop(){clearInterval(playing);playing=null}
function manual(){notice();stop();realtime=false;$('auto').checked=false}
function seek(i){manual();cut=+i;renderMinutes()}
function chooseDate(d){manual();date=d;$('date').value=d;cut=max();render()}
$('date').onchange=e=>chooseDate(e.target.value);
$('position').oninput=e=>seek(e.target.value);
$('end').onclick=()=>seek(max());
$('events').onclick=e=>{let b=e.target.closest('[data-seek]');if(b)seek(+b.dataset.seek)};
$('play').onclick=()=>{
 if(playing){stop();renderMinutes();return}
 manual();if(cut>=max())cut=0;
 playing=setInterval(()=>{cut++;if(cut>=max())stop();renderMinutes()},330);renderMinutes()
};
$('detail').onclick=()=>{let on=$('events').hidden;$('detail').setAttribute('aria-expanded',String(on));set('detail',on?'收起明细 ⌃':'异动明细 ⌄');renderMinutes()};
function backtest(){
 const ds=datesList().filter(d=>d<=date&&npoints(DATA.days[d])===241).slice(-20);
 const counts=ds.map(d=>monitor(d,g(),240,z).events.length).sort((a,b)=>a-b),n=counts.length;
 const med=n?(counts[(n-1)>>1]+counts[n>>1])/2:0;
 set('backtest',g()[0]+'　·　截至所选日期，最近 '+n+' 个完整回放日共标出 '+sum(counts)+' 个异动分钟，单日中位数 '+med+' 次。');
 $('tickerStats').innerHTML='<table><thead><tr><th>组内产品</th><th>异动分钟数</th><th>单日中位数</th></tr></thead><tbody>'+Object.keys(g()[2]).map(c=>{
   const per=ds.map(d=>calc(d)[c].filter(v=>v!=null&&v>=z).length).sort((a,b)=>a-b);
   return '<tr><td>'+name(c)+'<small>'+c+'</small></td><td>'+sum(per)+'</td><td>'+(n?(per[(n-1)>>1]+per[n>>1])/2:0)+'</td></tr>'
 }).join('')+'</tbody></table>';
 set('coverage','当前可回放 '+dateLabel(datesList()[0])+' 至 '+dateLabel(datesList().at(-1))+'。每个交易日使用前 20 个已存完整日作基线。');
}
$('options').onclick=()=>{stop();renderMinutes();backtest();$('settings').showModal()};
$('close').onclick=()=>$('settings').close();
$('z').onchange=e=>{z=+e.target.value;try{localStorage.setItem('broad-etf-z',String(z))}catch{}backtest();renderMinutes()};
$('dl').onclick=()=>{
 const rows=[['日期','星期','时间','指数','点位','产品代码','成交量_份','成交额_元','Z','触发','来源']];
 for(let i=0;i<=cut;i++)for(const c of tracked.list){
 const q=calc(date)[c][i];rows.push([date,weekday(date),times[i],g()[0],tracked.points[i],c,day().f[c][0][i],day().f[c][1][i],q?.toFixed(5)??'',q!==null&&q>=z?1:0,day().src==='新浪'?'新浪估算成交额':day().src]);
 }
 rows.push([],['日期','星期','指数','指数收盘','产品代码','份额变化_亿份','单位净值','估算净申赎_亿元']);
 flows.forEach(f=>f.rows.forEach(r=>rows.push([f.date,weekday(f.date),g()[0],f.close,r.c,r.delta.toFixed(5),r.nav,r.cash.toFixed(6)])));
 const url=URL.createObjectURL(new Blob(['\uFEFF'+rows.map(x=>x.join(',')).join('\r\n')],{type:'text/csv;charset=utf-8'}));
 const a=document.createElement('a');a.href=url;a.download=g()[0]+'_'+date+'.csv';a.click();setTimeout(()=>URL.revokeObjectURL(url),3000);
};

// 区间起止日期独立于上方的指数选择、观察日期和回放位置。
const rangeIndex=$('rangeIndex'),rangeStart=$('rangeStart'),rangeEnd=$('rangeEnd');
rangeIndex.innerHTML='<option value="">全部</option>'+groups.map(([label,id])=>
 '<option value="'+id+'">'+label+'</option>').join('');
rangeIndex.onchange=refreshRange;
let rangeDates=[],fixedStart=null,fixedEnd=null;
function refreshRange(){
 const dates=flowDates();
 if(dates.length!==rangeDates.length||dates.some((d,i)=>d!==rangeDates[i])){
  rangeDates=dates;
  const options=dates.map(d=>'<option value="'+d+'">'+dateLabel(d)+'</option>').join('');
  rangeStart.innerHTML=rangeEnd.innerHTML=options;
  if(!dates.includes(fixedStart))fixedStart=null;
  if(!dates.includes(fixedEnd))fixedEnd=null;
 }
 rangeStart.value=fixedStart??dates[0];
 rangeEnd.value=fixedEnd??dates.at(-1);
 const {rows,days,baseline}=rangeFlows(dates,rangeStart.value,rangeEnd.value,rangeIndex.value);
 const valid=rows.filter(r=>r.cash!==null);
 const total=valid.length?sum(valid.map(r=>r.cash)):null;
 const peak=Math.max(0,...valid.map(r=>Math.abs(r.cash)));
 const counts=rows.map(r=>r.count);
 const min=Math.min(...counts),max=Math.max(...counts);
 const span=min===max?String(min):min+'–'+max;
 set('rangeSummary',rows.length+' 只 ETF · 区间 '+days+' 个交易日 · 每只计入 '+span+' 天');
 set('rangeTotal',signed(total));
 $('rangeTotal').className='money '+tone(total);
 $('rangeRows').innerHTML=rows.map(({c,group,cash,count})=>{
  const width=peak&&cash!==null?Math.abs(cash)/peak*50:0;
  return '<tr><td>'+name(c,group)+'<small>'+c+'</small></td><td>'+count+' / '+days+'</td>'+
   '<td aria-hidden="true"><div class="amountBar"><i class="'+tone(cash)+'" style="width:'+width+'%"></i></div></td>'+
   '<td class="'+tone(cash)+'">'+signed(cash)+'</td></tr>';
 }).join('');
 const notes=[];
 if(baseline)notes.push('最早记录 '+dateLabel(dates[0])+' 缺少前一交易日份额，仅作基准。');
 if(min<days-Number(baseline)){
  const end=rangeEnd.value;
  if(rows.every(r=>!DATA.daily[end]?.[r.c]))notes.push(dateLabel(end)+' 尚无日度数据。');
  notes.push('缺少份额或净值的日期按产品跳过，合计仅含可计算部分。');
 }
 if(valid.length<rows.length)notes.push('“—”表示区间内暂无可计算数据。');
 notes.push('含起止日，逐日按份额变化 × 当日单位净值估算，汇总后取两位小数。');
 set('rangeNote',notes.join(''));
}
rangeStart.onchange=()=>{
 fixedStart=rangeStart.value;
 if(fixedStart>rangeEnd.value)fixedEnd=fixedStart;
 refreshRange();
};
rangeEnd.onchange=()=>{
 fixedEnd=rangeEnd.value;
 if(fixedEnd<rangeStart.value)fixedStart=fixedEnd;
 refreshRange();
};
$('rangeReset').onclick=()=>{fixedStart=fixedEnd=null;refreshRange()};
