"""从 web/ 和初始行情数据生成独立网页与本地服务模板。"""
import argparse
import gzip
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SERVICE = ROOT / "ETF本地服务"


def read(name):
    return (ROOT / "web" / name).read_text(encoding="utf-8")


def replace_once(source, marker, value):
    if source.count(marker) != 1:
        raise ValueError(f"模板中应恰好有一个 {marker!r}")
    return source.replace(marker, value)


def render(service):
    page = read("page.html")
    app = read("app.js")
    if service:
        page = replace_once(page, "</style>", read("service.css") + "</style>")
        page = replace_once(page, '<div id="notice"', read("status.html") + '<div id="notice"')
        page = page.replace("更新分时", "跟随最新")
        page = replace_once(page, "<title>重点宽基 ETF 观察看板</title>",
                            "<title>宽基 ETF · 本地监测服务</title>")
        start = page.index("<h3>行情更新")
        end = page.index("<p>腾讯分时采用", start)
        page = page[:start] + read("settings.html") + page[end:]
        page = page.replace('　<a href="https://tushare.pro/document/2?doc_id=387" target="_blank" rel="noreferrer">Tushare</a>', "")
        app = app.replace("notice();stop();realtime=false;$('auto').checked=false", "stop();tracking(false)")
        app = app.replace("date=historyDays().at(-1)", "date=datesList().at(-1)")
        app += read("service-ui.js")
        data = "@@BOOT@@"
    else:
        app += read("live.js")
        data = gzip.decompress((SERVICE / "seed.json.gz").read_bytes()).decode("utf-8")

    for tag, value in [
        ("@LICENSE@", read("chart-license.txt")),
        ("@CHART@", read("chart.js").split("//# sourceMappingURL")[0]),
        ("@ENGINE@", read("engine.js")),
        ("@APP@", read("sound.js") + app),
        ("@DATA@", data),
    ]:
        page = replace_once(page, tag, value)
    return page.encode("utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="仅比对已生成的文件")
    args = parser.parse_args()
    failed = False
    for target, service in [(ROOT / "ETF看板.html", False), (SERVICE / "index.html", True)]:
        content = render(service)
        if args.check:
            match = target.is_file() and target.read_bytes() == content
            failed |= not match
            print(target.name, "一致" if match else "缺失或不一致")
        else:
            target.write_bytes(content)
            print("已生成", target.name)
    return int(failed)


if __name__ == "__main__":
    raise SystemExit(main())
