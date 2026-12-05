"""排水设施领域服务：字段、状态和动作来自业务配置，数据处理骨架由基类复用。

清疏复查查回 / 复查接续确认两个动作不走通用状态机，而是分派到
``app.services.review.ReviewRecoveryService``，以保证转办幂等、点位去重、
主办认定与证据独立保留等跨记录规则集中在领域层。
"""
from __future__ import annotations

from typing import Any

from app.services.base import BaseModuleService
from app.services.review import review_service


class DrainageService(BaseModuleService):
    MODULE = "drainage"
    ENTITY = "排水设施"
    OPERATION_TERM = "设施确认"
    ACTION_HOLD = None
    LIST_FIELDS = ["设施编号", "设施类型", "堵塞程度", "疏通记录", "负责人", "附注"]
    REQUIRED_FIELDS = ["设施编号", "设施类型", "堵塞程度"]
    STATUS_ORDER = ["草稿", "待确认", "已确认", "已撤回"]
    ACTION_RULES = {"设施确认": "已确认", "提交确认": "待确认", "撤回记录": "已撤回"}
    NEGATIVE_ACTIONS = ["撤回记录"]
    # 清疏复查场景的扩展动作：动作名与前端按钮、验收脚本中的中文口径保持一致；
    # 短别名兼容只说「查回 / 接续」的调用。
    REVIEW_ACTIONS = {
        "清疏复查查回": "recover",
        "查回": "recover",
        "复查接续确认": "continue",
        "接续确认": "continue",
        "接续": "continue",
    }

    def run_action(self, entry_id: int, action: str) -> tuple[dict[str, Any] | None, str]:
        if action in self.REVIEW_ACTIONS:
            return review_service.action_for_drainage_entry(
                entry_id, action, kind=self.REVIEW_ACTIONS[action]
            )
        return super().run_action(entry_id, action)
