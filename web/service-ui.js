function notice(msg=''){$('notice').hidden=!msg;set('notice',msg)}
function displayStatus(s){
 const p=s.pending??[],m=s.missing??[];
 const warn=[s.minuteIssue,s.dailyIssue,m.length?'有 '+m.length+' 个交易日的分时待补齐':''].filter(Boolean);
 set('backend',warn.length?'自动重试中':s.session?'盘中每分钟采集':'休市时段');
 $('backend').classList.toggle('warn',!!warn.length);
 set('asof','行情 '+dateLabel(s.asOf));
 set('verified','净申赎已核对至 '+dateLabel(s.flowAsOf)+(p.length?' · '+p.length+' 日待补齐':''));
 set('health','服务启动于 '+dateLabel(s.started)+'。上次分时检查 '+(s.minuteCheck?dateLabel(s.minuteCheck,s.serverTime):'进行中')+'，上次日度核对 '+(s.dailyCheck?dateLabel(s.dailyCheck,s.serverTime):'进行中')+'。'+(p.length?'尚待披露的日期为 '+p.map(d=>dateLabel(d)).join('、')+'。':''));
 notice(warn.join('。'));
}
function tracking(on){
 realtime=on;$('auto').checked=on;
 set('refreshLabel',on?'跟随最新':'回到最新');
}
function jump(){
 stop();tracking(true);date=datesList().at(-1);cut=max();updateDates();render()
}
async function sync(){
 if(busy)return;
 busy=true;
 try{
  const r=await fetch('/api/sync?since='+DATA.version,{signal:AbortSignal.timeout(11000),cache:'no-store'});
  if(!r.ok)throw Error();
  const x=await r.json();
  displayStatus(x.status);
  if(x.version!==DATA.version||x.full){
   if(x.full){DATA.days={};DATA.daily={}}
   Object.assign(DATA.days,x.days);
   Object.assign(DATA.daily,x.daily);
   DATA.flowDates=x.flowDates;
   for(const d of Object.keys(DATA.days))if(!x.keep.includes(d))delete DATA.days[d];
   DATA.version=x.version;scores.clear();
   refreshRange();
   if(realtime||!datesList().includes(date))jump();
   else {updateDates();if(!playing)render()}
   if($('settings').open)backtest();
  }else if(realtime)showCards();
 }catch{
  set('backend','连接中断');$('backend').classList.add('warn');notice('本地服务暂时无法连接，当前显示缓存数据，正在重连。')
 }finally{busy=false}
}
$('refresh').onclick=()=>{jump();sync()};
$('auto').onchange=()=>{if($('auto').checked){$('settings').close();jump();sync()}else{tracking(false);renderMinutes()}};
document.addEventListener('visibilitychange',()=>{if(!document.hidden)sync()});
displayStatus(DATA.status);refreshRange();jump();setInterval(sync,8000);
