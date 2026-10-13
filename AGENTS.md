# DSHQuant 工作区规则（AGENTS.md）

> 本文件由 DeepSeek HARNESS 的 agent-instructions 自动加载，所有会话必须遵守。
> 优先级：本文 > 具体任务指令 > 个人偏好。

## 架构铁律：全部模块动态化

**所有模块必须是动态的：用 API 接入通讯、动态数据驱动渲染，禁止把数据/列表/配置写死在代码里。**

具体约束：

1. **前端页面**：一律通过 `LW.api.get('/api/...')` 拉取数据渲染；禁止在 HTML/JS 里硬编码业务数据（股票列表、策略列表、候选池、评分、状态）。
2. **后端模块**：任何"会变的东西"（市场注册表、数据源、股票池过滤、因子、persona 元数据、阈值、下单限额）必须放在**配置文件**（`config/*.yaml`）或**数据文件/数据库**中，代码只做读取与分发；提供对应 API 供前端消费。
3. **配置模板**：新增配置一律同时提供 `.example` 模板（开源包要求）；缺省值合理兜底，缺失不崩溃。
4. **通讯方式**：页面 ↔ 后端 = HTTP API；后端模块间 = 直接函数调用或服务接口；禁止前端直连数据库。
5. **例外**：性能缓存（如回测价格面板缓存）可用内存缓存；纯展示样式（CSS 颜色、动画）可写死。
6. **新增模块**：落地前先确认数据从哪来（API/配置/文件），先建数据通道再建 UI。

## 数据边界（不可违反）

- 市场：US equities 与 Bursa Malaysia（`config/markets.yaml`）。行情与基本面来自第三方（Yahoo、SEC EDGAR、FRED、BNM、OpenDOSM、EODHD），**禁止再分发**；只开源代码 + 获取脚本。
- Yahoo 日线不含退市股（幸存者偏差）——验证结果偏乐观，因子评级最高 watch，结论须注明。
- US 换手类因子只从 2016 年起验证（股本历史边界），之前的换手结论作废。
- 回测口径：收盘出信号、次日开盘执行、成本按 `config/markets.yaml`、结论分级 valid / watch / invalid——见 `backtest/market_validation.py` 与 `docs/markets-data.md`。

## 工作方式

- 低频、规则优先；买入只来自决策卡片（approve → buy list → order drafts），没有第二套推荐逻辑。
- AI personas 只评论卡片并记录跟踪，不生成订单；每笔订单都需人工 Send 确认，`config/broker.yaml` 默认 preview 不下单。输出不构成投资建议。
- 改动后必须回归验证（`python -m pytest tests` / 页面 200 / API 200 / 语法检查）。
