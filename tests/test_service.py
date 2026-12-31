"""只用临时数据库和模拟的 launchd、行情接口，避免影响正在运行的看板。"""
import datetime as dt
import io
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "ETF本地服务"))
import manage
import server as s


def now(t):
    return dt.datetime.fromisoformat("2026-12-15 " + t).replace(tzinfo=s.TZ)


class ServiceTests(unittest.TestCase):
    def test_daily_history_survives_minute_window(self):
        with tempfile.TemporaryDirectory() as folder:
            store = s.Store(Path(folder) / "history.sqlite")
            try:
                first = min(store.data["days"])
                prev = dt.date.fromisoformat(first)
                extra = [(prev - dt.timedelta(days=i)).isoformat() for i in range(1, 31)]
                for d in extra:
                    store.data["days"][d] = store.data["days"][first]
                oldest = min(extra)
                store.merge({}, {oldest: {"510300": [10000, 2.0]}})
                initial = store.snapshot()
                self.assertEqual(len(initial["days"]), 65)
                self.assertNotIn(oldest, initial["days"])
                self.assertEqual(initial["flowDates"], sorted(store.data["days"]))
                self.assertEqual(initial["daily"][oldest]["510300"], [10000, 2.0])
                store.merge({}, {oldest: {"510300": [11000, 2.0]}})
                delta = store.snapshot(initial["version"])
                self.assertFalse(delta["full"])
                self.assertEqual(delta["days"], {})
                self.assertEqual(delta["daily"], {oldest: {"510300": [11000, 2.0]}})
                self.assertFalse(store.snapshot(delta["version"])["daily"])
            finally:
                store.db.close()

    def test_schedule(self):
        for t in ("09:30", "11:30", "13:00", "15:00"):
            self.assertTrue(s.trading_tick(now(t)))
        for t in ("09:29", "12:45", "18:00"):
            self.assertFalse(s.trading_tick(now(t)))
        self.assertFalse(s.trading_tick(now("10:00") + dt.timedelta(days=4)))
        self.assertTrue(s.due_daily(now("08:35"), now("08:34"), False))
        self.assertTrue(s.due_daily(now("08:50"), now("08:35"), True))
        self.assertFalse(s.due_daily(now("08:49"), now("08:35"), True))
        self.assertEqual(s.expected_date(now("08:34")), "2026-12-13")
        self.assertEqual(s.expected_date(now("08:35")), "2026-12-14")
        for tick, last, poll, expected in [
            ("13:31:09", "13:30:08", "13:31:07", (True, False)),
            ("13:31:10", "13:31:08", "13:31:09", (False, False)),
            ("12:35:00", "11:32", "12:34:55", (False, False)),
            ("14:03:20", "11:32", "11:32", (True, True)),
        ]:
            self.assertEqual(s.quote_due(now(tick), now(last), now(poll)), expected)

    def test_delayed_disclosure(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "test.sqlite"
            store = s.Store(path)
            day = "2026-12-11"
            daily = store.data["daily"].pop(day)
            with store.db:
                store.db.execute("DELETE FROM records WHERE kind='daily' AND d=?", (day,))
            with patch.object(s.market, "navs", return_value={}), \
                    patch.object(s.market, "recover", return_value={}), \
                    patch.object(s.market, "daily_values", return_value={}) as fetch:
                self.assertTrue(s.daily_job(store, now("08:35")))
                self.assertIn(day, store.status["pending"])
                self.assertNotIn(day, store.data["daily"])
                fetch.return_value = {day: daily}
                s.daily_job(store, now("08:50"))
                self.assertIn(day, fetch.call_args.args[0])
                self.assertNotIn(day, store.status["pending"])
                self.assertEqual(store.status["dailyIssue"], "部分净值源暂不可用")
            store.db.close()
            reloaded = s.Store(path)
            self.assertEqual(reloaded.data["daily"][day], daily)
            reloaded.db.close()

    def test_login_handoff(self):
        state = {"pid": None, "live": 91}
        events = []

        def ctl(action, *args):
            events.append(action)
            if action == "bootstrap":
                self.assertEqual(state, {"pid": None, "live": 91})
                state["pid"] = 92
            elif action == "kickstart":
                self.assertEqual(state, {"pid": 92, "live": 92})
                state["pid"] = state["live"] = 93
            elif action == "print" and not state["pid"]:
                return subprocess.CompletedProcess(args, 113, "", "missing")
            return subprocess.CompletedProcess(args, 0, f"pid = {state['pid']}\n", "")

        def handoff(pid):
            events.append("handoff")
            self.assertEqual(state, {"pid": 92, "live": pid})
            state["live"] = 92

        with patch.object(manage, "ctl", ctl), \
                patch.object(manage, "plist", Path(__file__)), \
                patch.object(manage, "listening", side_effect=lambda: {state["live"]}), \
                patch.object(manage, "status", side_effect=lambda: dict(pid=state["live"])), \
                patch.object(manage, "owns_direct", return_value=True), \
                patch.object(manage, "stop_direct", handoff), redirect_stdout(io.StringIO()):
            manage.verify()
            self.assertLess(events.index("bootstrap"), events.index("handoff"))
            self.assertLess(events.index("handoff"), events.index("kickstart"))
            self.assertTrue(manage.managed())
            manage.start()
            self.assertEqual(events.count("bootstrap"), 1)
