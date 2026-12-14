import datetime as dt,json
import update_etf as u
import gzip
from pathlib import Path
D=json.loads(gzip.decompress((Path(__file__).resolve().parents[1]/'ETF本地服务/seed.json.gz').read_bytes()))
u.now=dt.datetime(2026,12,14,13,18)
u.start='2026-09-15';u.end='2026-12-14';u.provider='Tushare'
def api(api,fields,**kwargs):
 c=kwargs['ts_code'][:6]
 if api=='etf_share_size':
  return [dict(trade_date=d.replace('-',''),total_share=v[c][0],nav=v[c][1]) for d,v in D['daily'].items()]
 if api=='idx_mins':c=kwargs['ts_code'][-2:].lower()+c
 def minutes():
  for d,v in D['days'].items():
   if not kwargs['start_date'][:10]<=d<=kwargs['end_date'][:10]:continue
   for i in range(1,len(v['f']['588000'][0])):
    t=i+(570 if i<=120 else 660)
    rec=dict(trade_time=d+' %02d:%02d:00'%(t//60,t%60))
    if c in u.codes:rec.update(vol=v['f'][c][0][i],amount=v['f'][c][1][i],close=1)
    else:rec.update(close=v['i'][c][1][i])
    yield rec
 return minutes()
u.ts=api
res=u.run_ts()
assert len(res['days'])==41
assert res['days']['2026-12-11']['f']['588080'][0][177]==300141300
assert res['daily']['2026-12-11']==D['daily']['2026-12-11']
print('Tushare simulated schema passed')
