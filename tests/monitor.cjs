const fs = require('node:fs');
const assert = require('node:assert/strict');
const path = require('node:path');
const zlib = require('node:zlib');
const root = path.join(__dirname, '..');
const DATA = JSON.parse(zlib.gunzipSync(fs.readFileSync(path.join(root, 'ETF本地服务', 'seed.json.gz'))));
eval(fs.readFileSync(path.join(root, 'web', 'engine.js'), 'utf8') + `
assert.equal(dateLabel('2026-12-15 11:00'),'2026-12-15（周二） 11:00');
assert.equal(dateLabel('12-31 15:01:20','2027-01-01 08:35:00'),'12-31（周四） 15:01:20');
assert.equal(dateLabel('2024-02-29'),'2024-02-29（周四）');
assert.equal(dateLabel('—'),'—');
for(let i=0;i<7;i++)assert.equal(weekday('2026-12-'+(13+i)),'周'+'日一二三四五六'[i]);
const day='2026-12-11',g=groups[4];
for(const d of datesList()) for(const g of groups){
 const m=monitor(d,g,npoints(DATA.days[d])-1,3);
 assert(m.points.every(x=>x>0&&Number.isFinite(x)));
 assert(m.amounts.every(x=>x>=0&&Number.isFinite(x)));
 assert(!m.events.some(x=>x.i<5||x.i>=236));
 if(d<='2026-12-11')assert(Number.isFinite(flow(d,g).value));
}
assert.equal(flow(day,g).value.toFixed(2),'38.18');
assert.equal(monitor(day,g,240,3).events.length,5);
assert.equal(DATA.days[day].f['588080'][0][177],300141300);
assert(monitor(day,g,181,3).lit);assert(!monitor(day,g,182,3).lit);
console.log('异动、时间窗口与日度净申赎测试通过')
`);
