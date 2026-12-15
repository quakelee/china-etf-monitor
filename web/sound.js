// 所有指数共用一个铃声。只比较实时快照，不给历史红点补发提示。
const alertSound=(()=>{
 const button=document.getElementById('sound');
 const Audio=window.AudioContext||window.webkitAudioContext;
 const preference='broad-etf-sound',lastKey='broad-etf-sound-minute';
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
 button.onclick=async()=>{
  if(running()){
   enabled=false;
   context.close().catch(()=>{});
   context=null;
  }else{
   try{
    prepare();
    enabled=true;display();
    await context.resume();
    if(running())ring();
   }catch{unavailable();return}
  }
  try{localStorage.setItem(preference,enabled?'on':'off')}catch{}
  display();
 };
 try{enabled=localStorage.getItem(preference)==='on'}catch{}
 if(enabled){
  try{prepare();display()}catch{unavailable()}
 }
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
