import datetime as dt
import urllib.request as url
import time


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
    for i in range(2):
        try:
            req = url.Request(
                link,
                headers={
                    "Referer": ref,
                    "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/136.0.0.0 Safari/537.36",
                },
            )
            with url.build_opener(url.ProxyHandler({})).open(req, timeout=6) as h:
                return h.read().decode("utf-8-sig", "ignore")
        except Exception:
            if i == 1:
                raise
            time.sleep(0.7 + i)


def source(k, start=None, end=None):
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


def slot(t):
    m = 60 * int(t[:2]) + int(t[-2:])
    if 570 <= m <= 690:
        return m - 570
    if 780 < m <= 900:
        return m - 660


import json, math, logging
from concurrent.futures import ThreadPoolExecutor, as_completed


def parallel(keys, fn):
    with ThreadPoolExecutor(max_workers=6) as pool:
        tasks = {pool.submit(fn, k): k for k in keys}
        for future in as_completed(tasks):
            key = tasks[future]
            try:
                yield key, future.result()
            except Exception as exc:
                logging.warning("%s 拉取异常 %s", key, str(exc)[:140])


def length(day):
    return len(day["f"]["588080"][0])


def load_quotes(now, full=False):
    today = now.date().isoformat()
    hm = now.strftime("%H%M")

    def one(c):
        s = symbol(c)
        if full:
            rows = json.loads(source("qq-" + c))["data"][s]["data"]
        else:
            r = json.loads(
                get(
                    "https://web.ifzq.gtimg.cn/appstock/app/minute/query?code=" + s,
                    "https://gu.qq.com/",
                )
            )["data"][s]
            rows = [dict(r["data"], prec=r["qt"][s][4] if c in indices else 0)]
        out = {}
        for row in rows:
            d = dt.datetime.strptime(row["date"], "%Y%m%d").date().isoformat()
            if d > today or not full and d != today:
                continue
            vv = []
            aa = []
            ix = []
            v = a = 0
            for line in row["data"]:
                t, px, vol, amount = line.split()[:4]
                j = slot(t)
                if j is None:
                    continue
                if j != len(ix) or d == today and t > hm:
                    break
                p = float(px)
                vol = round(float(vol) * 100)
                amount = round(float(amount))
                if (
                    not (p > 0 and math.isfinite(p))
                    or c in codes
                    and (vol < v or amount < a)
                ):
                    break
                ix.append(p)
                vv.append(vol - v)
                aa.append(amount - a)
                v = vol
                a = amount
            if ix and (d == today or len(ix) == 241):
                if c in indices:
                    prev = float(row["prec"])
                    if prev <= 0 or not math.isfinite(prev):
                        continue
                    out[d] = [prev, ix]
                else:
                    out[d] = [vv, aa]
        return out

    results = dict(parallel(codes + indices, one))
    if len(results) != 19:
        raise ValueError("分时响应不齐")
    days = {}
    for d in set.intersection(*(set(v) for v in results.values())):
        n = min(len(v[d][1]) for v in results.values())
        days[d] = dict(
            src="腾讯",
            f={c: [a[:n] for a in results[c][d]] for c in codes},
            i={c: [results[c][d][0], results[c][d][1][:n]] for c in indices},
        )
    return days


def recover(dates):
    # 离线超过腾讯五日窗口时，仅按缺失月份补齐历史分时。
    by_month = {}
    for d in dates:
        by_month.setdefault(d[:7].replace("-", "/"), set()).add(d)
    days = {}
    for month, needed in by_month.items():

        def load(c):
            raw = source("sin-" + c + "-" + month)
            out = {}
            for encoded in raw.split('"')[1].split(","):
                if not encoded:
                    continue
                d, prev, rows = unpack(encoded)
                if d not in needed or len(rows) != 243:
                    continue
                rows = rows[1:122] + rows[123:]
                if c in codes:
                    out[d] = [[x[1] for x in rows], [round(px * v) for px, v in rows]]
                elif prev > 0 and min(x[0] for x in rows) > 0:
                    out[d] = [round(prev, 2), [round(x[0], 2) for x in rows]]
            return out

        for c, result in parallel(codes + indices, load):
            for d, pair in result.items():
                day = days.setdefault(d, dict(src="新浪", i={}, f={}))
                day["f" if c in codes else "i"][c] = pair
    return {d: r for d, r in days.items() if len(r["i"]) == 7 and len(r["f"]) == 12}


def navs():
    def load(c):
        out = {}
        for item in json.loads(source("nav-" + c))["Datas"]:
            v = item.get("DWJZ")
            if v and v != "--" and float(v) > 0 and math.isfinite(float(v)):
                out[dt.date.fromisoformat(item["FSRQ"]).isoformat()] = float(v)
        return out

    return dict(parallel(codes, load))


def daily_values(dates, nav):
    if not dates:
        return {}
    first = min(dates)
    last = max(dates)

    def query(k):
        if k.startswith("sh-"):
            return [
                (r["STAT_DATE"], r["SEC_CODE"], r["TOT_VOL"])
                for r in json.loads(source(k))["result"]
                if r["STAT_DATE"] == k[3:]
                and r["SEC_CODE"] in codes
                and r["SEC_CODE"][0] == "5"
            ]
        result = []
        for page in range(1, 7):
            data = json.loads(source(k + "-" + str(page), first, last))[0]
            result.extend(
                (r["size_date"], r["fund_code"], r["current_size"])
                for r in data["data"]
                if r["fund_code"] == k[3:]
            )
            if page >= int(data["metadata"]["pagecount"]):
                break
        return result

    result = {}
    keys = ["sh-" + d for d in sorted(dates, reverse=True)] + [
        "sz-" + c for c in codes if c[0] == "1"
    ]
    for _, values in parallel(keys, query):
        for d, c, total in values:
            price = nav.get(c, {}).get(d)
            if d not in dates or not price:
                continue
            try:
                shares = float(str(total).replace(",", ""))
            except ValueError:
                continue
            if shares > 0 and math.isfinite(shares):
                result.setdefault(d, {})[c] = [shares, price]
    return result
