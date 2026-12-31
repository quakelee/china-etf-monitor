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
const dates=flowDates();
const single=rangeFlows(dates,day,day);
assert.equal(single.rows.length,12);
const allRows=rangeFlows(dates,dates[0],day,'').rows;
for(const [,id,products] of groups){
 const selected=rangeFlows(dates,dates[0],day,id).rows;
 assert.deepEqual(selected.map(row=>row.c).sort(),Object.keys(products).sort());
 assert.deepEqual(selected,allRows.filter(row=>row.group[1]===id));
}
assert.equal(sum(rangeFlows(dates,day,day,g[1]).rows.map(r=>r.cash)).toFixed(2),'38.18');
for(const row of single.rows){
 assert.equal(row.count,1);
 assert.equal(row.cash,flow(day,row.group).rows.find(r=>r.c===row.c).cash);
}
assert(rangeFlows(dates,dates[0],dates[0]).rows.every(r=>r.cash===null&&r.count===0));
assert(rangeFlows(dates,dates.at(-1),dates.at(-1)).rows.every(r=>r.cash===null));
const sample=['2026-11-02','2026-11-03','2026-11-04','2026-11-05'];
DATA.daily={
 [sample[0]]:{'510300':[10000,1],'510310':[10000,1]},
 [sample[1]]:{'510300':[20000,2],'510310':[10000,3]},
 [sample[2]]:{'510300':[15000,3]},
 [sample[3]]:{'510300':[10000,4],'510310':[50000,3]}
};
const period=rangeFlows(sample,sample[1],sample[3]);
const product=c=>period.rows.find(r=>r.c===c);
assert.equal(product('510300').cash,-1.5);
assert.equal(product('510300').count,3);
assert.equal(product('510310').cash,0);
assert.equal(product('510310').count,1);
assert.equal(product('588000').cash,null);
assert.throws(()=>rangeFlows(sample,sample[2],sample[1]),RangeError);
console.log('区间汇总、首日基准、逐日净值、零净额和缺失值测试通过');
console.log('异动、时间窗口与日度净申赎测试通过')
`);
