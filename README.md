# DeepSeek HARNESS Quant · US / Bursa Malaysia

Low-frequency, rules-first stock selection for **US equities** and **Bursa Malaysia**, with a local web desk,
moomoo order routing and DeepSeek-powered AI personas.

The AI does not pick stocks. Decision cards come from factors that passed an after-cost validation; the AI
personas only comment on those cards, their calls are tracked, and every order is sent by a person.

```
data       Yahoo bars · Nasdaq Trader / Yahoo listings · SEC share counts and fundamentals · FRED / BNM / OpenDOSM macro
evidence   factor validation after costs (valid / watch / invalid) · L0 regime overlay · calendar-window tests
cards      top-N stocks by composite score of the non-invalid factors · approve / drop · buy list
orders     moomoo OpenD · preview / paper (US) / live · risk check · kill switch · fills booked into holdings
holdings   P&L marked at the latest close · stop-loss / trailing / take-profit exit alerts
personas   DeepSeek (any OpenAI-compatible LLM) reviews the cards; calls are recorded, never become orders
```

This repository started as an A-share system. The A-share code, pages and data connectors were removed in
v2.0.0; they remain in git history (last commit with them: `c1c001d`).

## Pages (http://127.0.0.1:8787)

| Menu | Page | Shows |
|---|---|---|
| 门户 | `/` | One row per market: data date, regime, cards, buy list, holdings, exit alerts, validation grades |
| 决策 | `/pitch` | Cards, approve/drop, buy list, moomoo order desk, AI personas, factor evidence, forward tracking |
| 持仓 | `/holdings` | Open and closed positions, P&L, exit alerts, "Record fill" |
| 因子 | `/factors` | Factor validation table, excess return by year, timing hypotheses |
| 回测 | `/backtest` | Validated portfolios vs the benchmark, after costs |
| 数据 | `/data` | Coverage of bars, symbols, share counts, SEC frames and macro series |
| 控制 | `/control` | DeepSeek HARNESS agent chat (optional, needs Node.js) |

## Setup (Windows)

Step-by-step checklist with expected outputs: [docs/windows-setup.md](docs/windows-setup.md).

```bat
REM 1. Python 3.12+ and packages
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt

REM 2. Config (all git-ignored; each has a .example template)
copy config\markets.yaml.example config\markets.yaml
copy config\market_personas.yaml.example config\market_personas.yaml
copy config\broker.yaml.example config\broker.yaml

REM 3. Keys: DeepSeek (接入API.cmd writes it), then add SEC_USER_AGENT to the same file
接入API.cmd
REM    harness\home\.credentials.yaml:  SEC_USER_AGENT: Your Name your@email.com

REM 4. First data download, validation and cards (see docs/markets-data.md)
.venv\Scripts\python data\market_update.py --market US --symbols --universe all --stocks-only --bars --shares --frames --macro
.venv\Scripts\python data\market_update.py --market MY --symbols --universe all --bars --shares --macro
.venv\Scripts\python backtest\market_validation.py --market US
.venv\Scripts\python backtest\market_timing.py --market US
.venv\Scripts\python strategy\market_pitch.py --market US

REM 5. Start (uses .venv automatically) and open http://127.0.0.1:8787
启动.cmd
```

Optional: install Node.js 18+ and run `harness\install.cmd` for the HARNESS chat on the 控制 page.
Orders need moomoo OpenD running and logged in; `config\broker.yaml` starts in `preview` mode, which never sends.

## Daily routine

`scripts\market_daily.cmd US` (after the US close) and `scripts\market_daily.cmd MY` (after 17:00 MYT) update bars,
rebuild the cards, sync moomoo orders and fills, print holdings and exit alerts, and ask the AI personas.
Schedule them with Windows Task Scheduler ([docs/markets-data.md](docs/markets-data.md)). Re-run the validation
and timing scripts monthly or after changing factors.

## Configuration

| File | Holds |
|---|---|
| `config/markets.yaml` | Markets, data providers, universe and filters, factors, costs, positions and exit rules, timing |
| `config/broker.yaml` | moomoo OpenD connection, preview / paper / live mode, order and daily caps, risk limits |
| `config/market_personas.yaml` | LLM endpoint and model, personas |
| `config/lists/*.csv` | Bursa PN17/GN3 exclusions, optional Shariah list |
| `config/params.yaml` | Optional: data directory and API keys |
| `harness/home/.credentials.yaml` | `DEEPSEEK_API_KEY`, `SEC_USER_AGENT`, other keys (environment variables take priority) |

## Layout

| Path | Role |
|---|---|
| `data/` | Market registry, providers, local SQLite stores (`data/cache/markets/<us,my>/`) |
| `backtest/` | Factor validation, timing tests, trading rules and costs |
| `factors/` | Factor calculations |
| `strategy/` | Cards, decisions, holdings, orders, personas, LLM client |
| `risk/` | Order risk check, stop rules |
| `broker/` | moomoo OpenD adapter |
| `deck/` · `ui_v2/` | Local web server and pages |
| `harness/` | DeepSeek HARNESS runtime and its chat bridge plugin |
| `tests/` | `python -m pytest tests` (offline; a fake moomoo connection stands in for OpenD) |

## Data and caveats

- Market data comes from third parties (Yahoo, SEC EDGAR, FRED, BNM, OpenDOSM, EODHD); it is not redistributed.
- Yahoo has no delisted stocks, so validation results are optimistic and factors are capped at "watch".
- US turnover factors are validated from 2016 (share-count history boundary).
- Signals use the close and trade at the next session's open, with the costs in `config/markets.yaml`.
- Research and education only. Not investment advice. See [docs/免责声明.md](docs/免责声明.md).

## Docs

[US / Bursa Malaysia data, validation, cards, holdings and orders](docs/markets-data.md) ·
[Windows checklist](docs/windows-setup.md) · [R&D notes](docs/RnD-US-Malaysia.md) ·
[Update and release](docs/更新与发布.md) · [Changelog](CHANGELOG.md)

## License

MIT.
