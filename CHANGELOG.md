# 更新日志

## v2.0.0（2026-10-14）

US / Bursa Malaysia only. The A-share system is removed (it remains in git history up to `c1c001d`).

- Pages: 门户 / 决策 / 持仓 / 因子 / 回测 / 数据 / 控制 now show the US / MY views only; sidebar footer shows each market's data date
- Server: `deck/deck_server.py` serves only the pages, `/api/markets*`, `/api/harness`, `/api/build_mode` and the HARNESS proxy
- Removed: A-share fetchers (Tushare / akshare / baostock / JQData), pipelines, factors, pools, pitch, risk scans, ETF map, validation scripts, `dev_auto.py`, 牛散 personas and their HARNESS skills, `assets/`
- `data/cache.py` is now a single-database reader (read-only connections, errors raise)
- `requirements.txt`: numpy, pandas, pyyaml, requests, yfinance, exchange_calendars, moomoo-api, pytest
- Fixes: data dir and `.venv` on Windows; `market_daily.cmd` updates bars; launcher fails clearly on a busy port and stops HARNESS on exit; a second server can no longer bind the same port on Windows; the API key wizard keeps other keys in the credentials file

## v1.0.9（2026-08-16）

- 牛散量化决策台（6 位牛散人格 + 全量数据快照）
- 排名引擎量价四强升级
- 控制页会话管理（筛选/删除/恢复）
- 同源代理稳定性
- ETF 嵌入排版修复

## v1.0.0（2026-08-16）

首个开源发布版本基线（代码 + HARNESS 运行时 + 演示数据 + 更新机制）。

- 全功能：Pitch 决策链 / 因子引擎 / 五池远期验证（含牛散主观）/ ETF 映射 / 全站 UI
- HARNESS 深度嵌入（桥接插件 + 7 空白牛散 skill + API Key 接入点）
- 动态化铁律落地：回测策略外部注册（config/strategies.yaml）、ETF 候选池配置化（config/etf_pool.yaml）
- 回测验收标准 skill（backtest-acceptance）
- 更新机制：scripts/update.py（manifest 驱动覆盖，用户配置/数据保护，应用前自动备份）

更新方式：见 docs/更新与发布.md
