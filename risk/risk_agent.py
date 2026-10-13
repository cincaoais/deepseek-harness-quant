# -*- coding: utf-8 -*-
"""
risk/risk_agent.py — Risk Agent（M4 纪律引擎核心，第15课原文落地）

来源：《AI量化交易从0到1》第15课《风险控制与资金管理》原文代码 + 落地增强
      （学习笔记/原文/第15课_风险控制与资金管理.md）

设计要点（原文核心原则）：
1. ★硬约束不可覆盖：仓位上限/回撤熔断写死；人工干预需特殊流程（双人确认）
2. ★独立数据源：Risk 用自己的数据（本项目 = data/cache.py，独立于策略层）
3. ★审计日志完整：每个决策记录 时间/请求/决策/理由，日志不可修改
4. ★降级策略：自身故障 → 安全模式（禁新开仓只能减仓）；风控故障不能跳过风控
5. ★否决权是架构属性：订单路径强制执行；普通策略路径不能绕过
6. ★安全层不做打折：超限返回 REDUCE 由仓位管理层重新下单，不静默缩放
   （"连续波动率目标和敞口缩放是仓位管理的职责；应急联锁只做硬限制"）

审核顺序（原文 check_order）：熔断 → 回撤 → 单笔 → 标的集中度 → 行业 → 总仓位

参数来源：config/broker.yaml risk 段（strategy/market_orders.py 传入）
"""
from dataclasses import dataclass
from enum import Enum
from datetime import datetime
from pathlib import Path
from typing import Optional



class Decision(Enum):
    APPROVE = "approve"
    REDUCE = "reduce"
    REJECT = "reject"


@dataclass
class RiskCheckResult:
    decision: Decision
    reason: str
    adjusted_size: Optional[float] = None
    ts: str = ""  # 审计：决策时间


class RiskAgent:
    """风险控制 Agent - 拥有一票否决权（M4 纪律引擎核心）"""

    def __init__(self, config: dict, audit_log: Optional[Path] = None):
        # ---- 硬约束（来自 broker.yaml risk 段）----
        self.max_single_position = config.get("max_position_pct", 0.10)   # 单笔上限 10%
        self.max_symbol_exposure = config.get("max_symbol_exposure", 0.20)  # 单标的 20%
        self.max_sector_exposure = config.get("max_industry_pct", 0.30)    # 行业 30%
        self.max_total_exposure = config.get("max_total_exposure", 0.80)   # 总仓位 80%
        ddl = config.get("drawdown_levels", {})
        self.drawdown_warning = ddl.get("warning", 0.05)        # 警戒 5%
        self.drawdown_stop = ddl.get("control", 0.10)           # 控制 10%
        self.drawdown_circuit = ddl.get("circuit_breaker", 0.15)  # 熔断 15%
        self.circuit_position = config.get("circuit_breaker_position", 0.30)  # 熔断后仓位 30%
        self.cooldown_days = config.get("circuit_breaker_cooldown_days", 5)  # 冷静期 5 天

        self.is_circuit_breaker_active = False
        self.circuit_breaker_at = None
        self.audit_log = audit_log or (Path(__file__).resolve().parent.parent / "logs" / "risk_audit.log")

    # ---------- 审核（原文 check_order 完整逻辑）----------
    def check_order(self, symbol: str, size: float, current_portfolio: dict,
                    current_drawdown: float, sector: str = "") -> RiskCheckResult:
        """审核订单请求 → APPROVE / REDUCE(缩小) / REJECT"""
        # ① 熔断检查
        if self.is_circuit_breaker_active:
            return self._result(Decision.REJECT, "熔断冷静期：禁止新建仓（只可减仓）")
        # ② 回撤检查
        if current_drawdown >= self.drawdown_circuit:
            self._trigger_circuit_breaker(current_drawdown)
            return self._result(Decision.REJECT, f"回撤 {current_drawdown:.1%} ≥ 熔断线 {self.drawdown_circuit:.0%}，触发熔断")
        if current_drawdown >= self.drawdown_stop:
            return self._result(Decision.REJECT, f"回撤 {current_drawdown:.1%} ≥ 控制线 {self.drawdown_stop:.0%}：停止新开仓")
        # ③ 单笔上限（REDUCE 而非静默打折 —— 缩放是仓位管理的职责）
        if size > self.max_single_position:
            return self._result(Decision.REDUCE, f"单笔 {size:.1%} > 上限 {self.max_single_position:.1%}，缩小至上限",
                                adjusted_size=self.max_single_position)
        # ④ 标的集中度
        cur_sym = current_portfolio.get(symbol, 0.0)
        if cur_sym + size > self.max_symbol_exposure:
            allowed = self.max_symbol_exposure - cur_sym
            if allowed <= 0:
                return self._result(Decision.REJECT, f"标的 {symbol} 已达集中度上限 {self.max_symbol_exposure:.0%}")
            return self._result(Decision.REDUCE, f"标的集中度限制，缩小至 {allowed:.1%}", adjusted_size=allowed)
        # ⑤ 行业集中度（有行业信息时）
        if sector:
            cur_sector = sum(v for k, v in current_portfolio.items() if k.startswith(sector))
            if cur_sector + size > self.max_sector_exposure:
                allowed = self.max_sector_exposure - cur_sector
                if allowed <= 0:
                    return self._result(Decision.REJECT, f"行业 {sector} 已达上限 {self.max_sector_exposure:.0%}")
                return self._result(Decision.REDUCE, f"行业集中度限制，缩小至 {allowed:.1%}", adjusted_size=allowed)
        # ⑥ 总仓位
        total = sum(current_portfolio.values()) + size
        if total > self.max_total_exposure:
            return self._result(Decision.REJECT, f"总仓位 {total:.1%} 将超过上限 {self.max_total_exposure:.0%}")
        return self._result(Decision.APPROVE, "全部风控检查通过")

    # ---------- 回撤状态机（原文 check_drawdown）----------
    def check_drawdown(self, current_drawdown: float) -> str:
        """返回当前回撤状态：normal / reduce_risk / stop_new_positions / circuit_breaker"""
        if current_drawdown >= self.drawdown_circuit:
            self._trigger_circuit_breaker(current_drawdown)
            return "circuit_breaker"
        if current_drawdown >= self.drawdown_stop:
            return "stop_new_positions"
        if current_drawdown >= self.drawdown_warning:
            return "reduce_risk"
        return "normal"

    def _trigger_circuit_breaker(self, dd: float):
        """触发熔断：只可减仓至 circuit_position，进入冷静期"""
        self.is_circuit_breaker_active = True
        self.circuit_breaker_at = datetime.now()
        self._audit("CIRCUIT_BREAKER_TRIGGERED", f"回撤 {dd:.1%}，减仓至 {self.circuit_position:.0%}，冷静期 {self.cooldown_days} 天")

    def check_cooldown(self) -> bool:
        """冷静期是否已过（自动恢复）"""
        if not self.is_circuit_breaker_active or self.circuit_breaker_at is None:
            return True
        days = (datetime.now() - self.circuit_breaker_at).days
        if days >= self.cooldown_days:
            self.is_circuit_breaker_active = False
            self._audit("CIRCUIT_BREAKER_RESET", f"冷静期 {days} 天结束，恢复正常")
            return True
        return False

    # ---------- 审计（原文原则3：日志不可修改）----------
    def _result(self, decision: Decision, reason: str, adjusted_size: Optional[float] = None) -> RiskCheckResult:
        res = RiskCheckResult(decision=decision, reason=reason,
                              adjusted_size=adjusted_size, ts=datetime.now().strftime("%Y-%m-%d %H:%M:%S"))
        self._audit(decision.value, reason, adjusted_size)
        return res

    def _audit(self, decision: str, reason: str, adjusted_size: Optional[float] = None):
        """每次决策写审计日志（追加，不可修改）"""
        try:
            self.audit_log.parent.mkdir(parents=True, exist_ok=True)
            line = (f"[{datetime.now():%Y-%m-%d %H:%M:%S}] {decision} | {reason}"
                    + (f" | adjusted={adjusted_size:.4f}" if adjusted_size is not None else "") + "\n")
            with open(self.audit_log, "a", encoding="utf-8") as f:
                f.write(line)
        except Exception:
            pass  # 审计失败不阻塞风控（但理论上不应发生）


# ============================================================
# 仓位模型（第10/15课原文落地：Half-Kelly + Van Tharp + 贝叶斯 Kelly）
# ============================================================
