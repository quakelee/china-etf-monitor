#!/usr/bin/env python3
"""仅限本机的宽基 ETF 看板。后台采集与浏览器生命周期独立。"""

import argparse, datetime as dt, gzip, json, logging, logging.handlers
import os, sqlite3, threading, time, math
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit, parse_qs
import market

ROOT = Path(__file__).resolve().parent
TZ = dt.timezone(dt.timedelta(hours=8))


def clock():
    return dt.datetime.now(TZ)


def encode(x):
    return json.dumps(
        x, ensure_ascii=False, allow_nan=False, separators=(",", ":")
    ).encode()


def in_session(now):
    t = now.strftime("%H%M")
    return now.weekday() < 5 and ("0930" <= t <= "1130" or "1300" <= t <= "1500")


def trading_tick(now):
    t = now.strftime("%H%M")
    return in_session(now) or (
        now.weekday() < 5
        and t in ("1131", "1132", "1501", "1502", "1503", "1506", "1515", "1530")
    )


def due_daily(now, previous, pending):
    if previous is None:
        return True
    if previous > now:
        return True
    for h, m in [(8, 35), (9, 15), (17, 15)]:
        if previous < now.replace(hour=h, minute=m, second=0, microsecond=0) <= now:
            return True
    return pending and (now - previous).total_seconds() >= (
        900 if 8 <= now.hour < 20 else 3600
    )


def expected_date(now):
    # 早于 08:35 时只核对更早日期。周末仍能取得周五的披露资料。
    return (
        now.date() - dt.timedelta(days=1 if now.strftime("%H%M") >= "0835" else 2)
    ).isoformat()


def save_guard(d, day):
    dt.date.fromisoformat(d)
    n = market.length(day)
    if not 1 <= n <= 241:
        raise ValueError("分钟数不正确")
    for c in market.codes:
        for arr in day["f"][c]:
            if len(arr) != n or not all(math.isfinite(x) and x >= 0 for x in arr):
                raise ValueError("成交数据不正确")
    for c in market.indices:
        prev, values = day["i"][c]
        if len(values) != n or not all(
            math.isfinite(x) and x > 0 for x in values + [prev]
        ):
            raise ValueError("指数数据不正确")


class Store:
    def __init__(self, dbpath):
        self.lock = threading.RLock()
        self.db = sqlite3.connect(dbpath, check_same_thread=False)
        self.db.execute(
            "create table if not exists records(kind text, d text, payload blob,primary key(kind,d))"
        )
        self.data = {"days": {}, "daily": {}}
        for k, d, v in self.db.execute("select kind,d,payload from records order by d"):
            self.data[k][d] = json.loads(v)
        self.ver = time.time_ns() // 1000
        self.changes = {}
        self.boot = self.ver
        self.status = dict(
            minuteCheck="",
            dailyCheck="",
            minuteIssue="",
            dailyIssue="",
            pending=[],
            missing=[],
            started=clock().strftime("%Y-%m-%d %H:%M:%S"),
        )
        if not self.data["days"]:
            seed = json.loads(gzip.decompress((ROOT / "seed.json.gz").read_bytes()))
            self.merge(seed["days"], seed["daily"])

    def merge(self, days, daily):
        with self.lock:
            changes = {}
            for d, row in days.items():
                save_guard(d, row)
                old = self.data["days"].get(d)
                if old and (
                    market.length(old) > market.length(row)
                    or old["src"] == "腾讯"
                    and row["src"] == "新浪"
                ):
                    continue
                if old != row:
                    changes["days", d] = row
            for d, values in daily.items():
                dt.date.fromisoformat(d)
                old = self.data["daily"].get(d, {})
                if not all(
                    c in market.codes
                    and len(p) == 2
                    and all(math.isfinite(x) and x > 0 for x in p)
                    for c, p in values.items()
                ):
                    raise ValueError("份额或净值异常")
                if old != {**old, **values}:
                    changes["daily", d] = {**old, **values}
            if not changes:
                return
            with self.db:
                self.db.executemany(
                    "insert or replace into records values(?,?,?)",
                    [(k, d, encode(row)) for (k, d), row in changes.items()],
                )
            self.ver += 1
            for (k, d), row in changes.items():
                self.data[k][d] = row
                self.changes[k, d] = self.ver

    def note(self, **kw):
        with self.lock:
            self.status.update(kw)

    def latest(self):
        d = max(self.data["days"])
        n = market.length(self.data["days"][d]) - 1
        t = n + (570 if n <= 120 else 660)
        return d + " %02d:%02d" % (t // 60, t % 60)

    def snapshot(self, after=0):
        with self.lock:
            days = self.data["days"]
            daily = self.data["daily"]
            keys = sorted(days)[-65:]
            latest = max(
                (
                    d
                    for prev, d in zip(keys, keys[1:])
                    if len(daily.get(d, {})) == 12 and len(daily.get(prev, {})) == 12
                ),
                default="—",
            )
            status = dict(
                self.status,
                asOf=self.latest(),
                flowAsOf=latest,
                session=in_session(clock()),
                service="LocalETFBoard",
                pid=os.getpid(),
                serverTime=clock().strftime("%Y-%m-%d %H:%M:%S"),
            )
            full = not self.boot <= after <= self.ver
            out = dict(status=status, version=self.ver, full=full, keep=keys)
            # 区间统计只需日度份额、净值及交易日期。分钟数据仍限制为最近 65 日。
            flow_dates = sorted(days.keys() | daily.keys())
            if full or after != self.ver:
                out["flowDates"] = flow_dates
            for k, dates in (("days", keys), ("daily", flow_dates)):
                out[k] = {
                    d: self.data[k][d]
                    for d in dates
                    if d in self.data[k]
                    and (full or self.changes.get((k, d), 0) > after)
                }
            return out

    def check_days(self, now, nav):
        with self.lock:
            limit = expected_date(now)
            known = set(self.data["days"])
            for series in nav.values():
                known.update(series)
            required = sorted(d for d in known if d <= limit)[-62:]
            missing = [
                d
                for d in required
                if d not in self.data["days"]
                or market.length(self.data["days"][d]) < 241
            ]
            pending = [d for d in required if len(self.data["daily"].get(d, {})) < 12]
            return missing, pending, required


def minute_job(store, now, full=False):
    try:
        result = market.load_quotes(now, full)
        store.merge(result, {})
        latest = store.latest()
        issue = ""
        if in_session(now):
            if latest[:10] != now.date().isoformat():
                issue = "尚未收到今天的分时，可能休市或行情延迟"
            elif (
                now - dt.datetime.fromisoformat(latest).replace(tzinfo=TZ)
            ).total_seconds() > 180 and now.strftime("%H%M") not in (
                "1300",
                "1301",
                "1302",
            ):
                issue = "行情源延迟，显示最近有效分钟"
        elif not result:
            issue = "分时未更新，保留已有数据"
        store.note(minuteCheck=clock().strftime("%m-%d %H:%M:%S"), minuteIssue=issue)
        logging.info("分时检查 %s %s", latest, issue)
    except Exception:
        store.note(minuteIssue="分时请求未完成，保留已有数据并自动重试")
        logging.exception("分时抓取异常")


def daily_job(store, now):
    try:
        nav = market.navs()
        missing, pending, required = store.check_days(now, nav)
        targets = set(pending + required[-2:])
        if targets:
            store.merge({}, market.daily_values(targets, nav))
        if missing:
            store.merge(market.recover(missing), {})
        missing, pending, _ = store.check_days(now, nav)
        issue = "" if len(nav) == 12 else "部分净值源暂不可用"
        store.note(
            dailyCheck=clock().strftime("%m-%d %H:%M:%S"),
            dailyIssue=issue,
            pending=pending,
            missing=missing,
        )
        logging.info("日度核对完成，待披露 %s，待补分时 %s", pending, missing)
        return bool(pending or missing or issue)
    except Exception:
        store.note(dailyIssue="日度核对未完成，保留已有数据并自动重试")
        logging.exception("日度核对异常")
        return True


def quote_due(now, last_check, last_poll):
    woke = last_poll is None or (now - last_poll).total_seconds() > 75
    key = now.replace(second=0, microsecond=0)
    return (
        woke
        or (
            now.second >= 7
            and trading_tick(now)
            and (last_check is None or last_check < key)
        ),
        woke,
    )


def quote_loop(store):
    previous = None
    last_poll = None
    while True:
        now = clock()
        due, woke = quote_due(now, previous, last_poll)
        last_poll = now
        if due:
            full = woke or now.strftime("%H%M") in ("0930", "1506")
            minute_job(store, now, full)
            previous = now
        time.sleep(1.5 if trading_tick(now) else 5)


def daily_loop(store):
    previous = None
    pending = True
    while True:
        now = clock()
        if (
            due_daily(now, previous, pending)
            or previous
            and (now - previous).total_seconds() > 12 * 3600
        ):
            pending = daily_job(store, now)
            previous = now
        time.sleep(10)


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        host = self.headers.get("Host", "").lower()
        if host not in (
            "127.0.0.1:" + str(self.server.server_port),
            "localhost:" + str(self.server.server_port),
        ):
            self.send_error(403)
            return
        u = urlsplit(self.path)
        if u.path == "/":
            initial = self.server.store.snapshot()
            initial.update(groups=market.groups, source="公开行情")
            body = self.server.template.replace(
                b"@@BOOT@@", encode(initial).replace(b"<", b"\\u003c")
            )
            mime = "text/html"
        elif u.path == "/api/sync":
            try:
                rev = int(parse_qs(u.query).get("since", ["0"])[0])
            except ValueError:
                self.send_error(400)
                return
            body = encode(self.server.store.snapshot(rev))
            mime = "application/json"
        elif u.path == "/api/status":
            st = self.server.store
            body = encode(st.snapshot(st.ver)["status"])
            mime = "application/json"
        elif u.path == "/favicon.ico":
            self.send_response(204)
            self.end_headers()
            return
        else:
            self.send_error(404)
            return
        self.send_response(200)
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Type", mime + "; charset=utf-8")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header(
            "Content-Security-Policy",
            "default-src 'self'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'; frame-ancestors 'none'; base-uri 'none'",
        )
        if len(body) > 3000 and "gzip" in self.headers.get("Accept-Encoding", ""):
            body = gzip.compress(body, compresslevel=2)
            self.send_header("Content-Encoding", "gzip")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        try:
            self.wfile.write(body)
        except (BrokenPipeError, ConnectionResetError):
            pass


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--launch-agent", action="store_true")
    parser.add_argument("--port", type=int, default=8717)
    parser.add_argument("--data", type=Path, default=ROOT / "data")
    args = parser.parse_args()
    os.umask(0o077)
    args.data.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(message)s",
        handlers=[
            logging.handlers.RotatingFileHandler(
                args.data / "service.log",
                maxBytes=1024 * 1024,
                backupCount=3,
                encoding="utf8",
            )
        ],
    )
    import errno

    deadline = time.monotonic() + (35 if args.launch_agent else 0)
    while True:
        try:
            server = ThreadingHTTPServer(("127.0.0.1", args.port), Handler)
            break
        except OSError as exc:
            if exc.errno != errno.EADDRINUSE or time.monotonic() >= deadline:
                raise
            time.sleep(0.3)
    server.store = Store(args.data / "etf.sqlite3")
    server.template = (ROOT / "index.html").read_bytes()
    if args.launch_agent:
        import subprocess, re

        info = subprocess.run(
            ["/bin/launchctl", "print", f"gui/{os.getuid()}/local.etfboard.agent"],
            capture_output=True,
            text=True,
            timeout=8,
        )
        matched = bool(re.search(rf"^\s*pid = {os.getpid()}\s*$", info.stdout, re.M))
        server.store.note(launchdVerified=matched)
        logging.info("登录服务 PID=%d，launchd 进程核对=%s", os.getpid(), matched)
        if matched:
            (ROOT / "direct.pid").unlink(missing_ok=True)
    for worker in (quote_loop, daily_loop):
        threading.Thread(target=worker, args=(server.store,), daemon=True).start()
    logging.info("已启动 http://127.0.0.1:%d/", args.port)
    server.serve_forever()


if __name__ == "__main__":
    main()
