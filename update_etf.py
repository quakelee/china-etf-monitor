#!/usr/bin/env python3
"""重点宽基 ETF 看板数据更新工具。仅需 Python 3.9+ 标准库。
python3 update_etf.py             # 公开源更新同目录看板
python3 update_etf.py --tushare   # 读取环境变量 TUSHARE_TOKEN
公开源读取新浪历史分时、腾讯近期分时、沪深交易所份额和天天基金净值。
为减少重复抓取沿用看板内已有的早期日度数据，重查最近三个交易日。
"""

import datetime as dt
import urllib.request as url
import json, time, concurrent.futures, os
from pathlib import Path


def unpack(s):
    """读取新浪财经历史分时格式 136，按低位优先读取可变宽度的成交量和价格增量。"""
    alphabet = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/"
    bits = sum(alphabet.index(c) << (6 * i) for i, c in enumerate(s))
    pos = 0

    def read(n=1, signed=False):
        nonlocal pos
        assert 0 <= n < 54
        out = bits >> pos & ((1 << n) - 1)
        pos += n
        return out - (1 << n) if signed and n and out >> (n - 1) else out

    if read(12) != 136:
        raise ValueError("非分时序列")
    v = 63 - read(6)
    date = dt.date(1970, 1, 1) + dt.timedelta(days=7657 + read(18, True))
    a, p, b, toggle, unit, zero, prec = [
        read(w) for w in ([3, 3, 4, 1, 1, 1, 5] if not v else [4, 4, 4, 1, 1, 1, 3])
    ]
    widths = [b, p, a]
    tail, size = (read(3), read(3)) if v else (2, 5)
    value = prev = read(size * 6)
    result = []
    while pos < len(s) * 6 and (pos // 6 != len(s) - 1 or (len(result) ^ tail) & 7):
        modify = not toggle or read()
        vol = 0
        for j in range(3):
            if modify and read():
                sign = 2 * read() - 1
                widths[j] += sign
                while read():
                    widths[j] += sign
            exact = j != 0 or not unit or read()
            field = read(3 * widths[j] + 7 * (j == 0 and exact), j != 0)
            if j == 0:
                vol = field if exact else field * 100
                if (
                    vol == 0
                    and (v > 1 or len(result) < 241)
                    and (not zero or not read())
                ):
                    break
            if j == 1:
                value += field
        result.append((value / 10**prec, vol))
    return date.isoformat(), prev / 10**prec, result


groups = [
    [
        "沪深300",
        "sh000300",
        {"510300": "华泰柏瑞", "510310": "易方达", "510330": "华夏", "159919": "嘉实"},
    ],
    ["上证50", "sh000016", {"510050": "华夏"}],
    ["中证500", "sh000905", {"510500": "南方"}],
    ["中证1000", "sh000852", {"512100": "南方", "159845": "华夏"}],
    ["科创50", "sh000688", {"588000": "华夏", "588080": "易方达"}],
    ["创业板指", "sz399006", {"159915": "易方达"}],
    ["中证A500", "sh000510", {"563360": "华泰柏瑞"}],
]
codes = [c for _, _, cs in groups for c in cs]
indices = [x[1] for x in groups]


def symbol(c):
    return ("sz" if c.startswith("1") else "sh") + c if len(c) == 6 else c


def get(link, ref="https://finance.sina.com.cn/"):
    for i in range(3):
        try:
            req = url.Request(
                link,
                headers={
                    "Referer": ref,
                    "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/136.0.0.0 Safari/537.36",
                },
            )
            with url.build_opener(url.ProxyHandler({})).open(req, timeout=10) as h:
                return h.read().decode("utf-8-sig", "ignore")
        except Exception:
            if i == 2:
                raise
            time.sleep(0.7 + i)


def source(k):
    kind, c = k.split("-")[:2]
    s = symbol(c)
    if kind == "qq":
        return get(
            "https://web.ifzq.gtimg.cn/appstock/app/day/query?code=" + s,
            "https://gu.qq.com/",
        )
    if kind == "sin":
        return get(
            "https://finance.sina.com.cn/realstock/company/"
            + s
            + "/hisdata/"
            + k.split("-")[2]
            + ".js"
        )
    if kind == "nav":
        return get(
            "https://fundmobapi.eastmoney.com/FundMNewApi/FundMNHisNetList?FCODE="
            + c
            + "&pageIndex=1&pageSize=90&deviceid=Wap&plat=Wap&product=EFund&version=2.0.0",
            "https://fundf10.eastmoney.com/",
        )
    if kind == "sh":
        return get(
            "https://query.sse.com.cn/commonQuery.do?isPagination=false&sqlId=COMMON_SSE_ZQPZ_ETFZL_XXPL_ETFGM_SEARCH_L&STAT_DATE="
            + k[3:],
            "https://www.sse.com.cn/market/funddata/volumn/etfvolumn/",
        )
    if kind == "sz":
        return get(
            "https://www.szse.cn/api/report/ShowReport/data?SHOWTYPE=JSON&CATALOGID=scsj_fund_jjgm&jjlb=ETF&txtStart="
            + start
            + "&txtEnd="
            + end
            + "&txtDm="
            + c
            + "&TABKEY=tab1&PAGENO="
            + k.split("-")[2],
            "https://www.szse.cn/",
        )


def fetch(k):
    fn = cache / k.replace("/", "_")
    if fn.exists():
        return
    try:
        v = source(k)
        if k.startswith("sin"):
            if "MLC_" not in v:
                raise ValueError("非分时数据")
        else:
            json.loads(v)
        fn.write_text(v, encoding="utf8")
    except Exception as e:
        print(k, str(e)[:120], flush=True)


def batch(keys):
    with concurrent.futures.ThreadPoolExecutor(4) as pool:
        list(pool.map(fetch, keys))


def slot(t):
    m = 60 * int(t[:2]) + int(t[-2:])
    if 570 <= m <= 690:
        return m - 570
    if 780 < m <= 900:
        return m - 660


def read(k):
    return json.loads((cache / k).read_text(encoding="utf8"))


def public_data():
    minutes = {}
    daily = {d: items.copy() for d, items in prior["daily"].items()}
    for c in codes + indices:
        for f in sorted(cache.glob("sin-" + c + "-*")):
            for line in f.read_text(encoding="utf8").split('"')[1].split(","):
                if not line:
                    continue
                date, prev, r = unpack(line)
                if len(r) != 243 or date == end and hm < "1500":
                    continue
                r = r[1:122] + r[123:]
                day = minutes.setdefault(date, {"src": "新浪", "f": {}, "i": {}})
                if c in codes:
                    day["f"][c] = [
                        [x[1] for x in r],
                        [round(px * vol) for px, vol in r],
                    ]
                else:
                    day["i"][c] = [round(prev, 2), [round(x[0], 2) for x in r]]
    minutes = {
        d: r for d, r in minutes.items() if len(r["f"]) == 12 and len(r["i"]) == 7
    }
    if len(minutes) < 21:
        raise ValueError("完整分时历史不足 21 日，请检查新浪财经连接或切换 Tushare")
    dates = sorted(minutes)[-43:]
    batch(["sh-" + d for d in dates if d in dates[-3:] or len(daily.get(d, {})) < 12])
    shares = {c: {} for c in codes}
    for f in cache.glob("sh-*"):
        for r in json.loads(f.read_text(encoding="utf8"))["result"]:
            if r["SEC_CODE"] in shares:
                shares[r["SEC_CODE"]][r["STAT_DATE"]] = float(r["TOT_VOL"])
    for f in cache.glob("sz-*"):
        for r in json.loads(f.read_text(encoding="utf8"))[0]["data"]:
            if r["fund_code"] in shares:
                shares[r["fund_code"]][r["size_date"]] = float(
                    r["current_size"].replace(",", "")
                )
    for c in codes:
        if not (cache / ("nav-" + c)).exists():
            continue
        for r in read("nav-" + c)["Datas"]:
            d = r["FSRQ"]
            if d in shares[c] and r["DWJZ"] not in (None, "", "--"):
                daily.setdefault(d, {})[c] = [shares[c][d], float(r["DWJZ"])]
    return minutes, daily


def recent(minutes):
    temp = {}
    batch(["qq-" + c for c in codes + indices])
    for c in codes + indices:
        if not (cache / ("qq-" + c)).exists():
            continue
        for r in read("qq-" + c)["data"][symbol(c)]["data"]:
            d = dt.datetime.strptime(r["date"], "%Y%m%d").date().isoformat()
            vv = []
            aa = []
            ix = []
            vol = amt = 0
            for line in r["data"]:
                t, price, volume, amount = line.split()[:4]
                idx = slot(t)
                if idx is None:
                    continue
                if idx != len(ix) or end == d and t > hm:
                    break
                price = float(price)
                volume = round(float(volume) * 100)
                amount = round(float(amount))
                if price <= 0 or (c in codes and (volume < vol or amount < amt)):
                    break
                ix.append(price)
                vv.append(volume - vol)
                aa.append(amount - amt)
                vol = volume
                amt = amount
            item = temp.setdefault(d, {"src": "腾讯", "f": {}, "i": {}})
            if c in codes:
                item["f"][c] = [vv, aa]
            else:
                item["i"][c] = [float(r["prec"]), ix]
    for d, r in temp.items():
        if len(r["f"]) != 12 or len(r["i"]) != 7:
            continue
        n = min(
            [len(x[0]) for x in r["f"].values()] + [len(x[1]) for x in r["i"].values()]
        )
        if n == 0 or (n != 241 and (d != end or d in minutes)):
            continue
        for x in r["f"].values():
            x[0] = x[0][:n]
            x[1] = x[1][:n]
        for x in r["i"].values():
            x[1] = x[1][:n]
        minutes[d] = r
    return minutes


def dataset(minutes, daily):
    dates = sorted(minutes)[-43:]
    return {
        "groups": groups,
        "days": {d: minutes[d] for d in dates},
        "daily": {d: daily[d] for d in dates if d in daily},
        "source": provider,
    }


def run_public():
    months = sorted(
        {(now - dt.timedelta(days=i)).strftime("%Y/%m") for i in range(0, 77, 7)}
    )
    print("读取交易所份额、基金净值和历史分时…", flush=True)
    batch(
        ["nav-" + c for c in codes]
        + ["sz-" + c + "-" + str(n) for c in codes if c[0] == "1" for n in [1, 2, 3, 4]]
    )
    batch(["sin-" + c + "-" + m for m in reversed(months) for c in codes + indices])
    minutes, daily = public_data()
    for d, item in prior["days"].items():
        if (
            d in minutes
            and item["src"] == "腾讯"
            and len(item["f"]["588000"][0]) == 241
        ):
            minutes[d] = item
    fresh = recent(minutes)
    if max(fresh) < max(prior["days"], default=""):
        raise ValueError("未取到最新分时。")
    return dataset(fresh, daily)


def ts(api, fields, **params):
    """仅向 Tushare 官方 HTTPS 地址提交请求。Token 不写入文件。"""
    token = os.environ.get("TUSHARE_TOKEN", "").strip()
    if not token:
        raise ValueError("请先在本机设置 TUSHARE_TOKEN，或去掉 --tushare 使用公开源。")
    req = url.Request(
        "https://api.tushare.pro",
        data=json.dumps(
            dict(api_name=api, token=token, fields=fields, params=params)
        ).encode(),
        headers={"Content-Type": "application/json"},
    )
    with url.build_opener(url.ProxyHandler({})).open(req, timeout=35) as r:
        reply = json.load(r)
    if reply.get("code") != 0:
        raise ValueError(
            api
            + " 返回错误 "
            + str(reply.get("code"))
            + "，请检查 Token、权限和接口配额。"
        )
    data = reply["data"]
    return [dict(zip(data["fields"], r)) for r in data["items"]]


def run_ts():
    """按 30 个自然日分窗，避免超过单次 8000 条。"""
    minutes = {}
    daily = {}
    for c in codes + indices:
        ticker = symbol(c)[2:] + "." + symbol(c)[:2].upper()
        print("读取 Tushare", ticker, flush=True)
        series = {}
        for offset in [0, 30, 60]:
            first = (now - dt.timedelta(days=offset + 29)).strftime("%Y-%m-%d 09:00:00")
            last = (now - dt.timedelta(days=offset)).strftime("%Y-%m-%d 15:00:00")
            isfund = c in codes
            for row in ts(
                "etf_mins" if isfund else "idx_mins",
                "trade_time,close,vol,amount",
                ts_code=ticker,
                freq="1min",
                start_date=first,
                end_date=last,
            ):
                t = row["trade_time"]
                d = t[:10]
                i = slot(t[11:16])
                if i is not None:
                    series.setdefault(d, {})[i] = row
        previous = None
        for d, rows in sorted(series.items()):
            if not all(i in rows for i in range(1, 241)):
                continue
            day = minutes.setdefault(d, {"src": "Tushare", "i": {}, "f": {}})
            if c in codes:
                # 无独立集合竞价记录时，将开盘交易额保留在首根一分钟柱。
                day["f"][c] = [
                    [round(float(rows.get(i, {}).get(key) or 0)) for i in range(241)]
                    for key in ("vol", "amount")
                ]
            else:
                prices = [
                    round(float(rows.get(i, rows[1])["close"]), 2) for i in range(241)
                ]
                if previous is not None:
                    day["i"][c] = [previous, prices]
                previous = prices[-1]
        if c in codes:
            for x in ts(
                "etf_share_size",
                "trade_date,total_share,nav",
                ts_code=ticker,
                start_date=start.replace("-", ""),
                end_date=end.replace("-", ""),
            ):
                d = dt.datetime.strptime(x["trade_date"], "%Y%m%d").date().isoformat()
                if x["total_share"] and x["nav"]:
                    daily.setdefault(d, {})[c] = [
                        float(x["total_share"]),
                        float(x["nav"]),
                    ]
    mins = {d: r for d, r in minutes.items() if len(r["f"]) == 12 and len(r["i"]) == 7}
    if len(mins) < 21:
        raise ValueError("Tushare 完整交易日不足，未替换原数据。")
    return dataset(mins, daily)


def validate(new, old):
    import math

    calendar = sorted(new["days"])
    if len(calendar) < 21 or len(calendar) < len(old["days"]) - 1:
        raise ValueError("可用分钟历史不足。")
    complete = [d for d in calendar if len(new["days"][d]["f"]["588000"][0]) == 241]
    old_full = [d for d in old["days"] if len(old["days"][d]["f"]["588000"][0]) == 241]
    if max(complete) < max(old_full):
        raise ValueError("最新完整日早于原有数据。")
    if any(calendar[0] < d < calendar[-1] and d not in calendar for d in old_full):
        raise ValueError("新历史缺少已有交易日。")
    for d in calendar:
        item = new["days"][d]
        dt.date.fromisoformat(d)
        n = len(item["f"]["588000"][0])
        if not 1 <= n <= 241 or n != 241 and d != end:
            raise ValueError(d + " 分钟数异常")
        for c in codes:
            for values in item["f"][c]:
                if len(values) != n or any(
                    not math.isfinite(x) or x < 0 for x in values
                ):
                    raise ValueError(c + " 成交数据异常")
        for c in indices:
            prev, x = item["i"][c]
            if len(x) != n or any(not math.isfinite(v) or v <= 0 for v in [prev] + x):
                raise ValueError(c + " 指数点位异常")
    valid = [d for d in complete if all(c in new["daily"].get(d, {}) for c in codes)]
    if len(valid) < min(30, len(complete) - 2) or valid[-1] < complete[-2]:
        raise ValueError("日度份额或净值数据不足。")
    return complete, valid


def main():
    import argparse, tempfile

    global cache, now, start, end, hm, provider, prior
    parser = argparse.ArgumentParser(
        description="刷新同目录的 ETF看板.html。默认使用无需密钥的公开源。"
    )
    parser.add_argument(
        "--tushare",
        action="store_true",
        help="只用 Tushare 的历史分钟、份额与净值，需 TUSHARE_TOKEN 和相应权限",
    )
    parser.add_argument(
        "--html",
        type=Path,
        default=Path(__file__).resolve().with_name("ETF看板.html"),
        help="要更新的 HTML 路径",
    )
    parser.add_argument("--output", type=Path, help="另存路径，默认刷新原文件")
    args = parser.parse_args()
    page = args.html.read_text(encoding="utf8")
    header, sep, rest = page.partition('<script type="application/json" id="seed">')
    if not sep:
        raise ValueError("看板数据标签不存在，请确认 HTML 路径。")
    original, tag, tail = rest.partition("</script>")
    old = json.loads(original)
    now = dt.datetime.now(dt.timezone(dt.timedelta(hours=8)))
    start = (now - dt.timedelta(days=90)).date().isoformat()
    end = now.date().isoformat()
    hm = now.strftime("%H%M")
    provider = "Tushare" if args.tushare else "公开行情"
    prior = old if old["source"] == provider else {"daily": {}, "days": {}}
    print("正在更新 12 只 ETF、7 个指数，数据源为" + provider, flush=True)
    with tempfile.TemporaryDirectory() as folder:
        cache = Path(folder)
        data = run_ts() if args.tushare else run_public()
    complete, valid = validate(data, old)
    payload = json.dumps(
        data, ensure_ascii=False, allow_nan=False, separators=(",", ":")
    ).replace("<", r"\u003c")
    dest = args.output or args.html
    with tempfile.NamedTemporaryFile(
        mode="w", dir=dest.parent, delete=False, encoding="utf8"
    ) as stream:
        stream.write(header + sep + payload + tag + tail)
    os.replace(stream.name, dest)
    print("已保存", dest)
    print("完整分时截至", complete[-1], "，全组份额与净值截至", valid[-1])
    if valid[-1] != complete[-1]:
        print("最新交易日份额或净值尚未齐全，披露后请再次运行。")


if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        raise SystemExit("更新未完成，原文件保留。" + str(e))
