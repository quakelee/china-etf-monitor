# 重点宽基 ETF 观察看板

在本机查看 12 只宽基 ETF 的分钟成交额、对应指数走势、异常放量和日度净申赎估算。可在沪深 300、上证 50、中证 500、中证 1000、科创 50、创业板指和中证 A500 之间切换，也可以回放历史交易日。

## 快速运行

使用 Python 3.10 或更新版本，只依赖标准库。在仓库根目录运行以下命令。

```sh
python3 -B ETF本地服务/server.py
```

打开 [本机看板](http://127.0.0.1:8717/)。服务仅监听本机回环地址。关闭网页不影响采集，前台进程可用 Ctrl+C 退出。若已安装登录项，直接访问看板即可。需要并行测试时加上 `--port 8718`。

点击页面顶部的「提示音关」开启并试听异动铃声。保持网页打开并跟随最新行情，7 个指数组同一分钟触发时只响一次。

## macOS 登录时自动运行

在 Finder 双击 `ETF本地服务/打开看板.command`，或在终端执行以下命令。

```sh
python3 -B ETF本地服务/manage.py install
python3 -B ETF本地服务/manage.py status
```

安装副本和数据库保存在 `~/Library/Application Support/LocalETFBoard`。更新源码后，依次运行 `manage.py stop` 和 `manage.py install` 更新副本。验证系统重新拉起服务、卸载和日志位置见[使用说明](ETF本地服务/使用说明.md)。

## 行情与计算口径

- 北京时间盘中每分钟采集腾讯分时，午休和盘后再次核对。每日 08:35 起检查前一交易日的份额和净值，披露延迟时自动重试。关机或休眠期间无法实时采集，启动或唤醒后会尝试补取近期记录。
- 分产品取此前 20 个完整交易日、同一交易时段前后各 5 分钟的正成交量，取自然对数后计算标准分数。开盘及收盘各 5 分钟屏蔽提醒，异动后卡片亮灯 5 分钟。放量无法确认买方身份。
- 日度净申赎按沪深交易所公布的份额变化乘当日单位净值估算。净值来自天天基金，缺失的历史分钟用新浪数据补取，历史成交额可能是估算值。行情可能延迟，数据仅供个人研究。

## 独立网页与开发

直接打开 [ETF看板.html](ETF看板.html) 即可离线查看内置样本。可选用以下命令刷新并另存独立网页，不影响后台数据库。

```sh
python3 -B update_etf.py --output ETF看板-更新.html
```

更新脚本默认使用公开行情。若已有 Tushare 分钟行情、份额和净值权限，可在本机设置环境变量 `TUSHARE_TOKEN` 并加上 `--tushare`。请勿将密钥写入源码。

`web/` 包含前端模板、计算逻辑、两种数据加载方式和 [Chart.js 许可](web/chart-license.txt)。`ETF本地服务/seed.json.gz` 是首次启动和离线构建共用的历史样本。修改前端后运行 `python3 -B build.py` 会用样本重新生成两份 HTML，独立网页中的自定义更新会被覆盖。

以下检查无需联网。最后两项需要 Node.js 18 或更新版本。登录项和 Tushare 测试使用模拟接口，不会操作系统服务或真实账户。

```sh
python3 -B build.py --check
python3 -B -m unittest discover -s tests
python3 -B -m tests.tushare_fixture
node tests/monitor.cjs
node tests/sound.cjs
```
