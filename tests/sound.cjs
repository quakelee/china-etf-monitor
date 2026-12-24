const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

const storage = new Map();
const notes = [];
const defaults = {}, error = {}, listeners = {};
let blocked = true;

const button = {
  contains(target) { return target === this; },
  classList: { toggle() {} }, querySelector() { return this; },
  setAttribute(name, value) { this[name] = value; },
};
class AudioContext {
  state = 'suspended';
  currentTime = 0;
  async resume() { if (!blocked) this.state = 'running'; }
  async close() { this.state = 'closed'; }
  createGain() {
    return {
      gain: { setValueAtTime() {}, linearRampToValueAtTime() {}, exponentialRampToValueAtTime() {} },
      connect() {},
    };
  }
  createOscillator() {
    return {
      frequency: {}, connect(gain) { return gain; },
      start(t) { notes.push([t, this.frequency.value]); }, stop() {},
    };
  }
}
function openBoard() {
  const src = fs.readFileSync(path.join(__dirname, '../web/sound.js'), 'utf8');
  return vm.runInNewContext(src + '\nalertSound.observe', {
    document: {
      getElementById: id => ({sound: button, defaultSound: defaults, soundSaveError: error})[id],
      addEventListener(type, fn) { listeners[type] = fn; },
    }, navigator: {}, window: {AudioContext},
    localStorage: {getItem: k => storage.get(k), setItem: (k,v) => storage.set(k,v)},
  });
}
(async () => {
  const pref = 'broad-etf-sound-default';
  storage.set('broad-etf-sound', 'off'); // 旧版临时静音不会覆盖新版默认值
  openBoard();
  assert.equal(defaults.checked, true);
  assert.equal(button.textContent, '恢复声音');
  blocked = false;
  listeners.click({target: {}});
  await new Promise(setImmediate);
  assert.equal(button.textContent, '提示音开');
  assert.equal(notes.length, 0);
  await button.onclick();
  assert.equal(button.textContent, '提示音关');
  assert.equal(defaults.checked, true);
  openBoard();
  await new Promise(setImmediate);
  assert.equal(button.textContent, '提示音开');
  defaults.checked = false;
  await defaults.onchange();
  assert.equal(storage.get(pref), 'off');
  assert.equal(button.textContent, '提示音关');
  openBoard();
  assert.equal(defaults.checked, false);
  assert.equal(button.textContent, '提示音关');
  defaults.checked = true;
  await defaults.onchange();
  assert.equal(storage.get(pref), 'on');
  assert.equal(button.textContent, '提示音开');
  assert.equal(notes.length, 0);
  defaults.checked = false;
  await defaults.onchange();
  const observe = openBoard();
  const tick = (cut, hit, z = 3) => observe(true, '2026-12-15', cut, hit, z);
  tick(100, 100);
  assert.equal(notes.length, 0);
  await button.onclick();
  assert.equal(button['aria-pressed'], 'true');
  assert.equal(storage.get(pref), 'off');
  assert.equal(notes.length, 4); // 试听两音，每音由基音和泛音构成
  assert.ok(notes[2][0] > notes[0][0] && notes[2][1] < notes[0][1]);
  tick(100, 100);
  tick(101, 100);
  assert.equal(notes.length, 4);
  tick(101, 101);
  tick(101, 101);
  tick(102, 101);
  assert.equal(notes.length, 8);
  tick(102, 102, 2.5); // 修改灵敏度
  observe(false, '2026-12-11', 160, 160, 2.5);
  tick(104, 104, 2.5); // 回到实时
  assert.equal(notes.length, 8);
  tick(105, 105, 2.5);
  assert.equal(notes.length, 12);
  await button.onclick();
  tick(106, 106, 2.5);
  assert.equal(notes.length, 12);
  const next = openBoard();
  await button.onclick();
  next(true,'2026-12-15',104,104,3);
  next(true,'2026-12-15',105,105,3); // 另一个标签已经响过
  assert.equal(notes.length, 16);
  next(true,'2026-12-16',104,-1,3);
  next(true,'2026-12-16',105,105,3);
  assert.equal(notes.length, 20);
  console.log('默认开启、偏好保存、临时静音、浏览器恢复、提示音试听、实时触发、去重、静音、回放与跨日测试通过');
})();
