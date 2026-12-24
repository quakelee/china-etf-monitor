// 所有指数共用一个铃声。只比较实时快照，不给历史红点补发提示。
const alertSound=(()=>{
 const button=document.getElementById('sound');
 const defaults=document.getElementById('defaultSound');
 const Audio=window.AudioContext||window.webkitAudioContext;
 const preference='broad-etf-sound-default',lastKey='broad-etf-sound-minute';
 let context,enabled=false,previous=null;
 const running=()=>enabled&&context?.state==='running';
 function display(){
  const active=running(),waiting=enabled&&!active;
  button.classList.toggle('waiting',waiting);
  button.setAttribute('aria-pressed',String(!!active));
  button.querySelector('span').textContent=active?'提示音开':waiting?'恢复声音':'提示音关';
  button.title=active?'关闭异动提示音':'点击开启并试听异动提示音';
 }
 function prepare(){
  if(!context||context.state==='closed'){
   context=new Audio();
   context.onstatechange=display;
  }
 }
 function ring(){
  // 两个略有重叠的音符，短起音、自然衰减，避免突兀的爆音。
  const start=context.currentTime+0.015;
  for(const [offset,pitch] of [[0,987.77],[0.19,783.99]]){
   for(const [ratio,volume] of [[1,0.135],[2.01,0.024]]){
    const tone=context.createOscillator(),gain=context.createGain(),t=start+offset;
    tone.frequency.value=pitch*ratio;
    gain.gain.setValueAtTime(0,t);
    gain.gain.linearRampToValueAtTime(volume,t+0.008);
    gain.gain.exponentialRampToValueAtTime(0.0001,t+0.72);
    tone.connect(gain).connect(context.destination);
    tone.start(t);tone.stop(t+0.74);
   }
  }
 }
 function unavailable(){
  enabled=false;display();
  button.querySelector('span').textContent='声音不可用';
  button.title='请允许网页播放声音后重试';
 }
 async function setSound(on,preview=false){
  enabled=on;
  if(!on){
   if(context){
    context.onstatechange=null;
    context.close().catch(()=>{});
    context=null;
   }
   display();
   return;
  }
  try{prepare()}catch{unavailable();return}
  const current=context;
  display();
  try{
   if(!running())await current.resume();
   if(current!==context)return;
   display();
   if(preview&&running())ring();
  }catch{if(current===context)display()}
 }
 // 旧版铃铛记录的是上一次临时状态，默认偏好单独保存。
 button.onclick=()=>setSound(!running(),true);
 defaults.onchange=()=>{
  const error=document.getElementById('soundSaveError');
  try{
   localStorage.setItem(preference,defaults.checked?'on':'off');
   error.hidden=true;
  }catch{error.hidden=false}
  return setSound(defaults.checked);
 };
 defaults.checked=true;
 try{defaults.checked=localStorage.getItem(preference)!=='off'}catch{}
 setSound(defaults.checked);
 // 遇到浏览器自动播放限制，借助首次点击或按键静默恢复，不补响旧异动。
 function unlock(event){
  if(enabled&&!running()&&!button.contains(event.target)&&event.target!==defaults)setSound(true);
 }
 document.addEventListener('click',unlock,true);
 document.addEventListener('keydown',unlock,true);
 function notify(key){
  const play=()=>{
   if(!running())return;
   try{
    if(localStorage.getItem(lastKey)===key)return;
    localStorage.setItem(lastKey,key);
   }catch{}
   try{ring()}catch{unavailable()}
  };
  // 多个同源看板打开时，按交易日与分钟去重。
  if(navigator.locks)navigator.locks.request(lastKey,play).catch(play);
  else play();
 }
 function observe(live,date,cut,hit,threshold){
  const old=previous;
  previous=live?{date,cut,hit,threshold}:null;
  if(!live||!old||old.date!==date||old.threshold!==threshold||!running())return;
  // 当前分钟的成交量可能在下一次采样时才达到阈值。
  if(hit<old.cut||hit<=old.hit||hit<0)return;
  notify(date+'/'+hit);
 }
 return {observe};
})();
