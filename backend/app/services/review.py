"""清疏复查查回领域服务。

业务背景：排水设施清疏复查的检查回执可能在服务端已实际受理后、回复途中中断。
巡查员通过「查回」按原转办号 / 回执凭据 / 设施点位找回同一次办理，再保持原办理
接续确认。规则在本文件内集中保证：

* 幂等：同一提交凭据（idempotency_key / 回执号）重复提交只查回原回执，绝不新建
  第二份同一记录；已确认的复查再次接续只返回原单。
* 去重以「点位」为准：同一条巡查路线上位置不同的积水点是不同转办，不得合并；
  同一点位的重复提交只保留一条可办理转办。
* 主办认定：同一转办下，首个被服务端实际送达并受理的合格回执所属班组为实际主办，
  与拍摄先后、回复是否中断无关；其余班组的合格照片作为独立现场证据永久保留。
* 设施未辨认的现场凭据只登记、可查询，状态停留在「待辨认」，不得先标完成、不得
  自动关联转办。
* 查回与接续结果回写日常巡查（patrol）待办行。
"""
from __future__ import annotations

from copy import deepcopy
from datetime import datetime
from typing import Any

from app.seed import FIELD_EVIDENCE, REVIEW_CASES, SEED_ROWS
from app.store import store

CASE_MODULE = "review_cases"
EVIDENCE_MODULE = "field_evidence"
PATROL_MODULE = "patrol"

STATUS_INTERRUPTED = "回复中断"
STATUS_READY = "待接续确认"
STATUS_CONFIRMED = "已确认"
STATUS_PENDING = "待办理"

# 回执（单条提交）层面的送达状态用词，与种子场景保持一致。
REPLY_DELIVERED = "已送达"
REPLY_INTERRUPTED = "中断"
REPLY_CONTINUED = "已接续确认"

# 查回时允许使用的凭据字段及其匹配优先级。
_CREDENTIAL_FIELDS = (
    "case_id",
    "transfer_no",
    "case_no",
    "receipt_no",
    "idempotency_key",
    "point_code",
    "facility_code",
    "side",
)


def now_text() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def _norm(value: Any) -> str:
    return str(value or "").strip().casefold()


class ReviewRecoveryService:
    """清疏复查查回：转办单、复查回执、现场证据与巡查待办回写。"""

    # ------------------------------------------------------------------ 查询
    def list_cases(
        self,
        *,
        keyword: str | None = None,
        status: str | None = None,
        point_code: str | None = None,
    ) -> list[dict[str, Any]]:
        rows = list(store.rows(CASE_MODULE))
        if status:
            rows = [row for row in rows if row.get("status") == status]
        if point_code:
            rows = [row for row in rows if row.get("point_code") == point_code]
        if keyword:
            needle = _norm(keyword)
            rows = [
                row
                for row in rows
                if needle in self._case_haystack(row)
            ]
        return rows

    def list_evidence(
        self,
        *,
        keyword: str | None = None,
        status: str | None = None,
        facility_identified: bool | None = None,
        case_id: int | None = None,
    ) -> list[dict[str, Any]]:
        rows = list(store.rows(EVIDENCE_MODULE))
        if status:
            rows = [row for row in rows if row.get("status") == status]
        if facility_identified is not None:
            rows = [
                row
                for row in rows
                if bool(row.get("facility_identified")) == facility_identified
            ]
        if case_id is not None:
            rows = [row for row in rows if row.get("case_id") == case_id]
        if keyword:
            needle = _norm(keyword)
            rows = [
                row
                for row in rows
                if needle in " ".join(
                    _norm(row.get(key))
                    for key in (
                        "evidence_no",
                        "file_name",
                        "team",
                        "point_code",
                        "location",
                        "facility_code",
                        "transfer_no",
                        "receipt_no",
                        "remark",
                    )
                )
            ]
        return rows

    def list_patrol_todos(self) -> list[dict[str, Any]]:
        """日常巡查待办：优先返回带复查回写字段的巡查行。"""
        return list(store.rows(PATROL_MODULE))

    def get_case(self, case_id: int) -> dict[str, Any] | None:
        return store.find(CASE_MODULE, int(case_id))

    def case_detail(self, case_id: int) -> dict[str, Any] | None:
        case = self.get_case(case_id)
        if case is None:
            return None
        evidence = [
            item
            for item in store.rows(EVIDENCE_MODULE)
            if item.get("case_id") == case_id
        ]
        return {**case, "evidence_items": evidence}

    # ------------------------------------------------------------- 查回核心
    def recover(self, payload: dict[str, Any]) -> dict[str, Any]:
        """按任意凭据查回同次办理；幂等，不新建任何记录。"""
        with store.edit_modules(CASE_MODULE, PATROL_MODULE) as txn:
            cases = txn[CASE_MODULE]
            patrol_rows = txn[PATROL_MODULE]
            case = self._find_case(payload, cases)
            if case is None:
                return {
                    "ok": False,
                    "recovered": False,
                    "message": "未找到与凭据对应的同次清疏复查办理，请核对原转办号或点位编号",
                    "case": None,
                    "evidence": [],
                }

            case["recover_count"] = int(case.get("recover_count", 0)) + 1
            already_confirmed = case.get("status") == STATUS_CONFIRMED
            if case.get("status") == STATUS_INTERRUPTED:
                case["status"] = STATUS_READY
            self._add_event(
                case,
                "查回成功",
                f"查回同次办理：原转办号 {case['transfer_no']}，点位 {case['point_code']}"
                f"（{case.get('side', '')}），实际主办 {case.get('lead_team') or '待送达认定'}",
            )
            case["updated_at"] = now_text()
            # 已确认的单再次查回时保持已确认回写，不把巡查待办改回未完成。
            self._writeback_patrol(patrol_rows, case, confirmed=already_confirmed)

            case_id = case["id"]
        detail = self.case_detail(case_id)
        return {
            "ok": True,
            "recovered": True,
            "message": (
                f"查回成功：找回原转办号 {detail['transfer_no']}，"
                f"未新建第二份记录；可继续原复查接续确认"
            ),
            "case": detail,
            "evidence": detail.get("evidence_items", []),
        }

    # ------------------------------------------------------------- 提交回执
    def submit_review(self, payload: dict[str, Any]) -> dict[str, Any]:
        """提交（或补传）复查回执与现场照片。

        同一 idempotency_key 重复提交返回原回执；同一点位复用同一转办；
        没有对应办理时按独立点位新建转办。interrupt_reply=True 时在服务端
        实际受理后把回执标记为「回复中断」，用于复现提交成功但回执丢失。
        """
        idem = str(payload.get("idempotency_key") or "").strip()
        with store.edit_modules(CASE_MODULE, EVIDENCE_MODULE, PATROL_MODULE) as txn:
            cases = txn[CASE_MODULE]
            evidence_rows = txn[EVIDENCE_MODULE]
            patrol_rows = txn[PATROL_MODULE]

            # 1) 幂等：同一提交凭据只认第一次实际受理。
            if idem:
                for existing_case in cases:
                    for receipt in existing_case.get("receipts", []):
                        if receipt.get("idempotency_key") == idem:
                            return {
                                "ok": True,
                                "duplicate": True,
                                "created": False,
                                "reply_interrupted": receipt.get("reply_state")
                                in (REPLY_INTERRUPTED, STATUS_INTERRUPTED),
                                "message": (
                                    f"同一提交凭据已实际送达，查回原回执 {receipt['receipt_no']}"
                                    f" 与原转办 {existing_case['transfer_no']}，未创建第二份记录"
                                ),
                                "case": self._snapshot_with_evidence(
                                    existing_case, evidence_rows
                                ),
                                "receipt": receipt,
                                "evidence": [
                                    item
                                    for item in evidence_rows
                                    if item.get("receipt_no") == receipt["receipt_no"]
                                ],
                            }

            # 2) 定位同次办理：case_id / 转办号 / 点位（位置去重）。
            case = self._resolve_case(payload, cases)
            created_case = False
            if case is None:
                case = self._build_case(payload, cases)
                cases.append(case)
                created_case = True
                self._add_event(
                    case,
                    "新建转办",
                    f"按独立点位 {case['point_code']} 新建清疏复查转办 {case['transfer_no']}",
                )

            # 3) 生成回执并登记证据。
            receipts = case.setdefault("receipts", [])
            delivery_order = max(
                (int(r.get("delivery_order", 0)) for r in receipts), default=0
            ) + 1
            receipt_no = str(payload.get("receipt_no") or "").strip() or self._next_receipt_no(
                receipts
            )
            photos = payload.get("evidence") or []
            evidence_items: list[dict[str, Any]] = []
            for index, photo in enumerate(photos, start=1):
                item = self._build_evidence(
                    photo=photo,
                    index=index,
                    case=case,
                    receipt_no=receipt_no,
                    team=str(payload.get("team") or "").strip(),
                    evidence_rows=evidence_rows,
                )
                evidence_rows.append(item)
                evidence_items.append(item)

            qualified = all(bool(p.get("qualified", True)) for p in photos) if photos else bool(
                payload.get("qualified", True)
            )
            is_lead = not case.get("lead_team") and qualified
            receipt = {
                "receipt_no": receipt_no,
                "idempotency_key": idem or f"auto-{receipt_no}",
                "case_id": case["id"],
                "transfer_no": case["transfer_no"],
                "team": str(payload.get("team") or "未署名班组").strip(),
                "inspector": payload.get("inspector") or "",
                "role": "主办班组" if is_lead else "补传班组",
                "delivery_order": delivery_order,
                "photo_taken_at": payload.get("photo_taken_at") or "",
                "network_restored_at": payload.get("network_restored_at") or "",
                "submitted_at": now_text(),
                "delivered_at": now_text(),
                "reply_state": REPLY_INTERRUPTED
                if payload.get("interrupt_reply")
                else REPLY_DELIVERED,
                "qualified": qualified,
                "photo_count": len(evidence_items),
                "evidence_nos": [item["evidence_no"] for item in evidence_items],
                "note": payload.get("note") or "",
            }
            receipts.append(receipt)

            if is_lead:
                case["lead_team"] = receipt["team"]
                case["lead_receipt_no"] = receipt_no
            if payload.get("interrupt_reply"):
                case["status"] = STATUS_INTERRUPTED
            elif case.get("status") in (STATUS_PENDING, STATUS_INTERRUPTED, ""):
                case["status"] = STATUS_READY

            self._add_event(
                case,
                "回执送达" if not payload.get("interrupt_reply") else "提交后回复中断",
                (
                    f"{receipt['team']} 提交回执 {receipt_no}（第 {delivery_order} 个送达），"
                    f"照片证据 {len(evidence_items)} 份"
                    + ("；服务端已受理但回执回复中断" if payload.get("interrupt_reply") else "")
                    + ("，认定为实际主办" if is_lead else "，材料作为独立证据保留")
                ),
            )
            case["updated_at"] = now_text()

            patrol_row = self._writeback_patrol(patrol_rows, case, confirmed=False)
            result = {
                "ok": True,
                "duplicate": False,
                "created": created_case,
                "reply_interrupted": bool(payload.get("interrupt_reply")),
                "message": (
                    f"复查回执 {receipt_no} 已实际受理，转办 {case['transfer_no']} 保持同一条记录"
                    + ("；回执回复中断，请用「查回」找回原转办号" if payload.get("interrupt_reply") else "")
                ),
                "case": self._snapshot_with_evidence(case, evidence_rows),
                "receipt": receipt,
                "evidence": evidence_items,
                "patrol": patrol_row,
            }
        return result

    # ------------------------------------------------------------- 新建转办
    def create_transfer(self, payload: dict[str, Any]) -> dict[str, Any]:
        """到达一条新的积水/清疏办理（如西侧新建），按独立点位建单。"""
        point_code = str(payload.get("point_code") or "").strip()
        if not point_code:
            return {"ok": False, "message": "缺少独立现场点位编号 point_code", "case": None}
        with store.edit_modules(CASE_MODULE, PATROL_MODULE) as txn:
            cases = txn[CASE_MODULE]
            patrol_rows = txn[PATROL_MODULE]
            existing = next(
                (case for case in cases if case.get("point_code") == point_code), None
            )
            if existing is not None:
                return {
                    "ok": True,
                    "duplicate": True,
                    "message": f"点位 {point_code} 已存在转办 {existing['transfer_no']}，未重复新建",
                    "case": existing,
                }
            case = self._build_case(payload, cases, status=STATUS_PENDING)
            cases.append(case)
            self._add_event(
                case,
                "新建到达",
                f"新建办理到达：{case['title']}，独立点位 {point_code}，转办号 {case['transfer_no']}",
            )
            patrol_row = self._writeback_patrol(patrol_rows, case, confirmed=False)
            return {
                "ok": True,
                "duplicate": False,
                "message": f"已新建独立转办 {case['transfer_no']}（点位 {point_code}）",
                "case": case,
                "patrol": patrol_row,
            }

    # ------------------------------------------------------------- 接续确认
    def continue_confirm(
        self, case_id: int, operator: str | None = None, note: str | None = None
    ) -> dict[str, Any]:
        """保持原复查办理不变，接续并确认原核对对象。不新建任何记录。"""
        with store.edit_modules(CASE_MODULE, EVIDENCE_MODULE, PATROL_MODULE) as txn:
            cases = txn[CASE_MODULE]
            evidence_rows = txn[EVIDENCE_MODULE]
            patrol_rows = txn[PATROL_MODULE]
            case = next((row for row in cases if row["id"] == int(case_id)), None)
            if case is None:
                return {
                    "ok": False,
                    "message": f"清疏复查办理 {case_id} 不存在或已归档",
                    "case": None,
                }
            if case.get("status") == STATUS_CONFIRMED:
                return {
                    "ok": True,
                    "already_confirmed": True,
                    "message": (
                        f"原复查 {case['transfer_no']} 已确认送达，"
                        "回复中断重试不会创建第二份同一记录"
                    ),
                    "case": self._snapshot_with_evidence(case, evidence_rows),
                }

            lead = self._lead_receipt(case)
            if lead is None or not case.get("lead_team"):
                return {
                    "ok": False,
                    "message": "该转办尚无实际送达且合格的主办复查回执，不能接续确认",
                    "case": self._snapshot_with_evidence(case, evidence_rows),
                }

            case["status"] = STATUS_CONFIRMED
            case["confirmed_at"] = now_text()
            case["confirm_operator"] = operator or "巡查员"
            lead["reply_state"] = REPLY_CONTINUED
            for item in evidence_rows:
                if item.get("case_id") == case["id"] and item.get("status") != "待辨认":
                    item["status"] = "已关联复查"
            self._add_event(
                case,
                "接续确认",
                (
                    f"保持原办理 {case['transfer_no']} 不变并接续确认；"
                    f"实际主办为 {case['lead_team']}（回执 {lead['receipt_no']}，"
                    f"首个实际送达）；其余班组现场材料作为独立证据保留"
                    + (f"；备注：{note}" if note else "")
                ),
            )
            case["updated_at"] = now_text()
            patrol_row = self._writeback_patrol(patrol_rows, case, confirmed=True)
            return {
                "ok": True,
                "already_confirmed": False,
                "message": (
                    f"已接续确认原转办 {case['transfer_no']}；"
                    f"实际主办：{case['lead_team']}"
                ),
                "case": self._snapshot_with_evidence(case, evidence_rows),
                "patrol": patrol_row,
            }

    # ------------------------------------------------------------- 凭据登记
    def register_evidence(self, payload: dict[str, Any]) -> dict[str, Any]:
        """登记一条现场凭据；设施未辨认时只留存可查，绝不标记完成。"""
        with store.edit_modules(EVIDENCE_MODULE, CASE_MODULE) as txn:
            evidence_rows = txn[EVIDENCE_MODULE]
            cases = txn[CASE_MODULE]
            identified = bool(payload.get("facility_identified"))
            case_id = payload.get("case_id")
            transfer_no = str(payload.get("transfer_no") or "").strip() or None
            if case_id is not None:
                case = next((c for c in cases if c["id"] == int(case_id)), None)
                if case is not None:
                    case_id = case["id"]
                    transfer_no = case["transfer_no"]
                    identified = True
            elif transfer_no:
                case = next(
                    (c for c in cases if c.get("transfer_no") == transfer_no), None
                )
                if case is not None:
                    case_id = case["id"]
                    identified = True
            else:
                case_id = None

            next_id = max((int(row.get("id", 0)) for row in evidence_rows), default=1000) + 1
            evidence_no = str(payload.get("evidence_no") or "").strip() or f"EV-REG-{next_id}"
            item = {
                "id": next_id,
                "evidence_no": evidence_no,
                "case_id": case_id,
                "transfer_no": transfer_no,
                "receipt_no": payload.get("receipt_no") or None,
                "team": payload.get("team") or "现场班组",
                "kind": payload.get("kind") or "现场凭据",
                "file_name": payload.get("file_name") or evidence_no,
                "photo_hash": payload.get("photo_hash") or "",
                "point_code": payload.get("point_code") or "",
                "location": payload.get("location") or "",
                "lng": payload.get("lng") or "",
                "lat": payload.get("lat") or "",
                "taken_at": payload.get("taken_at") or now_text(),
                "uploaded_at": now_text(),
                "qualified": bool(payload.get("qualified", True)),
                "facility_identified": identified,
                "facility_code": payload.get("facility_code") or ("" if not identified else ""),
                "status": "已关联复查" if identified and case_id else "待辨认",
                "remark": payload.get("remark") or (
                    "设施尚未辨认，保留可查现场凭据，不得先标为完成"
                    if not identified
                    else ""
                ),
            }
            evidence_rows.append(item)
            return {
                "ok": True,
                "message": (
                    f"现场凭据 {evidence_no} 已留存并可查"
                    + ("；已关联转办" if item["status"] == "已关联复查"
                       else "；设施未辨认，状态保持「待辨认」，未标记完成")
                ),
                "evidence": item,
            }

    # ------------------------------------------------------------- 演示重置
    def reset_demo(self) -> dict[str, Any]:
        """把场景数据恢复到任务初始状态，便于重复验收。"""
        with store.edit_modules(CASE_MODULE, EVIDENCE_MODULE, PATROL_MODULE) as txn:
            txn[CASE_MODULE][:] = deepcopy(REVIEW_CASES)
            txn[EVIDENCE_MODULE][:] = deepcopy(FIELD_EVIDENCE)
            seed_patrol = {row["id"]: row for row in SEED_ROWS["patrol"]}
            patrol_rows = txn[PATROL_MODULE]
            for idx, row in enumerate(patrol_rows):
                if row.get("id") in seed_patrol and row["id"] >= 4:
                    patrol_rows[idx] = deepcopy(seed_patrol[row["id"]])
            # 若运行期新增过场景巡查行（id>=7 且带复查字段），一并移除。
            txn[PATROL_MODULE][:] = [
                row for row in patrol_rows
                if not (isinstance(row.get("id"), int) and row["id"] >= 7
                        and (row.get("关联转办号") or row.get("点位位置", "").startswith(("J58", "沿河路"))))
            ]
        return {"ok": True, "message": "清疏复查查回场景已重置为初始状态"}

    # ------------------------------------------------- 排水通用动作适配
    def action_for_drainage_entry(
        self, entry_id: int, action: str, kind: str | None = None
    ) -> tuple[dict | None, str]:
        """供 /api/drainage/{id}/actions 通用动作端点复用。"""
        drainage_row = store.find("drainage", entry_id)
        if drainage_row is None:
            return None, f"排水设施 {entry_id} 不存在或已归档"
        code = str(drainage_row.get("设施编号") or "").strip()
        if kind is None:
            kind = "recover" if "查回" in action else "continue"
        if kind == "recover":
            result = self.recover({"credential": code})
            if not result["ok"]:
                return None, result["message"]
            return result["case"], result["message"]
        if kind == "continue":
            found = self._find_case({"credential": code}, list(store.rows(CASE_MODULE)))
            if found is None:
                return None, f"排水设施 {code} 没有可接续的清疏复查办理"
            result = self.continue_confirm(found["id"], operator="巡查员（排水页发起）")
            if not result["ok"]:
                return None, result["message"]
            return result["case"], result["message"]
        return None, f"动作「{action}」不属于排水设施清疏复查范围"

    # ------------------------------------------------------------- 内部工具
    def _find_case(self, payload: dict[str, Any], cases: list[dict[str, Any]]) -> dict[str, Any] | None:
        """按结构化字段或自由凭据定位唯一办理单；多匹配时按东/西方位与优先级消歧。"""
        if payload.get("case_id") is not None:
            return next((c for c in cases if c["id"] == int(payload["case_id"])), None)

        # 1) 结构化精确匹配。
        for field in ("transfer_no", "case_no", "point_code"):
            value = str(payload.get(field) or "").strip()
            if value:
                hit = next((c for c in cases if str(c.get(field, "")) == value), None)
                if hit:
                    return hit

        receipt_key = str(
            payload.get("receipt_no") or payload.get("idempotency_key") or ""
        ).strip()
        if receipt_key:
            for case in cases:
                for receipt in case.get("receipts", []):
                    if receipt.get("receipt_no") == receipt_key or receipt.get(
                        "idempotency_key"
                    ) == receipt_key:
                        return case

        facility = str(payload.get("facility_code") or "").strip()
        side = str(payload.get("side") or "").strip()
        if facility:
            hits = [
                c
                for c in cases
                if str(c.get("facility_code", "")) == facility
                and (not side or side in str(c.get("side", "")) or side in str(c.get("aliases", [])))
            ]
            if len(hits) == 1:
                return hits[0]
            if hits:
                return self._side_prefer(hits, side or payload.get("credential", ""))

        credential = str(payload.get("credential") or "").strip()
        if not credential:
            # 没有任何凭据时，若只有一个活动办理则返回它（便于前端默认载入）。
            active = [c for c in cases if c.get("status") != STATUS_CONFIRMED]
            return active[0] if len(active) == 1 else (cases[0] if len(cases) == 1 else None)

        needle = _norm(credential)
        # 2) 别名/字段值完全相等（归一化后）。
        exact_alias = [
            c
            for c in cases
            if needle in {_norm(a) for a in c.get("aliases", [])}
            or needle == _norm(c.get("transfer_no"))
            or needle == _norm(c.get("case_no"))
            or needle == _norm(c.get("point_code"))
        ]
        if len(exact_alias) == 1:
            return exact_alias[0]
        if len(exact_alias) > 1:
            return self._side_prefer(exact_alias, credential)

        # 3) 子串匹配整单语料。
        hits = [c for c in cases if needle in self._case_haystack(c)]
        if len(hits) == 1:
            return hits[0]
        if len(hits) > 1:
            return self._side_prefer(hits, credential)
        return None

    @staticmethod
    def _side_prefer(cases: list[dict[str, Any]], credential: str) -> dict[str, Any]:
        text = str(credential)
        want_east = "东" in text
        want_west = "西" in text
        if want_east or want_west:
            for case in cases:
                side = str(case.get("side", ""))
                if (want_east and "东" in side) or (want_west and "西" in side):
                    return case
        # 方位不明时优先尚未确认的办理，再按 id 稳定返回。
        return sorted(cases, key=lambda c: (c.get("status") == STATUS_CONFIRMED, c["id"]))[0]

    @staticmethod
    def _case_haystack(case: dict[str, Any]) -> str:
        parts = [
            case.get("title", ""),
            case.get("transfer_no", ""),
            case.get("case_no", ""),
            case.get("route", ""),
            case.get("facility_code", ""),
            case.get("facility_name", ""),
            case.get("side", ""),
            case.get("point_code", ""),
            case.get("location", ""),
            case.get("lead_team", ""),
            " ".join(case.get("aliases", [])),
        ]
        for receipt in case.get("receipts", []):
            parts.extend(
                [
                    receipt.get("receipt_no", ""),
                    receipt.get("idempotency_key", ""),
                    receipt.get("team", ""),
                    receipt.get("note", ""),
                ]
            )
        return _norm(" ".join(str(p) for p in parts))

    def _resolve_case(
        self, payload: dict[str, Any], cases: list[dict[str, Any]]
    ) -> dict[str, Any] | None:
        if payload.get("case_id") is not None:
            return next((c for c in cases if c["id"] == int(payload["case_id"])), None)
        transfer_no = str(payload.get("transfer_no") or "").strip()
        if transfer_no:
            hit = next((c for c in cases if c.get("transfer_no") == transfer_no), None)
            if hit:
                return hit
        point_code = str(payload.get("point_code") or "").strip()
        if point_code:
            # 点位是去重的唯一身份：同点位复用原单；明确给出但查无此点时必须新建，
            # 绝不允许按设施编号或巡查路线把不同位置的积水合并成同一复查。
            return next((c for c in cases if c.get("point_code") == point_code), None)
        return self._find_case(payload, cases)

    def _build_case(
        self, payload: dict[str, Any], cases: list[dict[str, Any]], *, status: str | None = None
    ) -> dict[str, Any]:
        next_id = max((int(c.get("id", 0)) for c in cases), default=0) + 1
        date = datetime.now().strftime("%Y%m%d")
        point_code = str(payload.get("point_code") or f"PT-NEW-{next_id:03d}").strip()
        transfer_no = str(payload.get("transfer_no") or "").strip() or (
            f"ZB-{date}-{point_code.replace('PT-', '').replace('-', '')[:12]}-{next_id:03d}"
        )
        side = str(payload.get("side") or "").strip()
        title = str(payload.get("title") or "").strip() or (
            f"{payload.get('facility_code') or point_code}{side}清疏复查"
        )
        return {
            "id": next_id,
            "case_no": str(payload.get("case_no") or f"QC-{date}-{next_id:03d}"),
            "transfer_no": transfer_no,
            "title": title,
            "route": str(payload.get("route") or "日常巡查路线"),
            "facility_code": str(payload.get("facility_code") or ""),
            "facility_name": str(payload.get("facility_name") or ""),
            "side": side,
            "point_code": point_code,
            "location": str(payload.get("location") or ""),
            "lng": str(payload.get("lng") or ""),
            "lat": str(payload.get("lat") or ""),
            "aliases": list(payload.get("aliases") or []),
            "source": str(payload.get("source") or "日常巡查转办"),
            "dispatched_at": now_text(),
            "status": status or STATUS_READY,
            "lead_team": None,
            "lead_receipt_no": None,
            "confirm_operator": None,
            "confirmed_at": None,
            "recover_count": 0,
            "patrol_id": payload.get("patrol_id"),
            "patrol_no": payload.get("patrol_no") or "",
            "created_at": now_text(),
            "updated_at": now_text(),
            "receipts": [],
            "events": [],
        }

    def _build_evidence(
        self,
        *,
        photo: dict[str, Any],
        index: int,
        case: dict[str, Any],
        receipt_no: str,
        team: str,
        evidence_rows: list[dict[str, Any]],
    ) -> dict[str, Any]:
        next_id = max((int(row.get("id", 0)) for row in evidence_rows), default=1000) + 1
        evidence_no = (
            photo.get("evidence_no")
            or f"EV-{case['id']:03d}-{receipt_no[-6:] if receipt_no else 'R'}{index:02d}"
        )
        identified = bool(case.get("facility_code")) and case.get("point_code") != ""
        return {
            "id": next_id,
            "evidence_no": evidence_no,
            "case_id": case["id"],
            "transfer_no": case["transfer_no"],
            "receipt_no": receipt_no,
            "team": photo.get("team") or team,
            "kind": photo.get("kind") or "合格照片",
            "file_name": photo.get("file_name") or f"photo-{index}.jpg",
            "photo_hash": photo.get("photo_hash") or "",
            "point_code": case.get("point_code", ""),
            "location": case.get("location", ""),
            "lng": case.get("lng", ""),
            "lat": case.get("lat", ""),
            "taken_at": photo.get("taken_at") or now_text(),
            "uploaded_at": now_text(),
            "qualified": bool(photo.get("qualified", True)),
            "facility_identified": identified,
            "facility_code": case.get("facility_code", ""),
            "status": "已关联复查",
            "remark": photo.get("remark") or "",
        }

    @staticmethod
    def _next_receipt_no(receipts: list[dict[str, Any]]) -> str:
        stamp = datetime.now().strftime("%Y%m%d")
        seq = len(receipts) + 1
        return f"HS-{stamp}-{seq:04d}"

    @staticmethod
    def _lead_receipt(case: dict[str, Any]) -> dict[str, Any] | None:
        lead_no = case.get("lead_receipt_no")
        if lead_no:
            hit = next(
                (r for r in case.get("receipts", []) if r.get("receipt_no") == lead_no),
                None,
            )
            if hit:
                return hit
        delivered = [
            r for r in case.get("receipts", []) if r.get("delivered_at")
        ]
        if not delivered:
            return case.get("receipts", [None])[0] if case.get("receipts") else None
        return sorted(delivered, key=lambda r: (r.get("delivered_at", ""), r.get("delivery_order", 0)))[0]

    @staticmethod
    def _add_event(case: dict[str, Any], kind: str, text: str) -> None:
        case.setdefault("events", []).append(
            {"at": now_text(), "type": kind, "text": text}
        )

    def _writeback_patrol(
        self, patrol_rows: list[dict[str, Any]], case: dict[str, Any], *, confirmed: bool
    ) -> dict[str, Any] | None:
        """把查回/接续结果回写日常巡查待办行；没有对应行时补建一条。"""
        row = None
        patrol_id = case.get("patrol_id")
        if patrol_id is not None:
            row = next((r for r in patrol_rows if r.get("id") == int(patrol_id)), None)
        if row is None:
            row = next(
                (r for r in patrol_rows if r.get("关联转办号") == case["transfer_no"]),
                None,
            )
        evidence_nos = [
            no
            for receipt in case.get("receipts", [])
            for no in receipt.get("evidence_nos", [])
        ]
        evidence_summary = (
            "、".join(evidence_nos) + f"（共{len(evidence_nos)}份现场凭据）"
            if evidence_nos
            else ""
        )

        location_parts = [
            part
            for part in (case.get("side"), case.get("point_code"), case.get("location"))
            if part
        ]
        values = {
            "点位位置": " / ".join(location_parts),
            "关联转办号": case["transfer_no"],
            "复查办理号": case["case_no"],
            "现场证据": evidence_summary,
        }
        if confirmed:
            values["实际主办班组"] = case.get("lead_team") or ""
            values["办理状态"] = STATUS_CONFIRMED
        elif case.get("status") == STATUS_PENDING:
            values["办理状态"] = "未办理"
            values.setdefault("实际主办班组", case.get("lead_team") or "")
        elif case.get("status") == STATUS_INTERRUPTED:
            values["办理状态"] = "回复中断·待查回接续"
            values["实际主办班组"] = case.get("lead_team") or "待送达认定"
        else:
            values["办理状态"] = "已查回·待接续确认"
            values["实际主办班组"] = case.get("lead_team") or "待接续认定"

        if row is None:
            next_id = max((int(r.get("id", 0)) for r in patrol_rows), default=0) + 1
            row = {
                "id": next_id,
                "status": "待确认" if not confirmed else STATUS_CONFIRMED,
                "pending": not confirmed,
                "abnormal": False,
                "巡查编号": case.get("patrol_no") or f"PATR-{case['transfer_no']}",
                "巡查路线": case.get("route", ""),
                "巡查日期": datetime.now().strftime("%Y-%m-%d"),
                "发现异常": case.get("title", ""),
                "负责人": "巡查员",
                "附注": "清疏复查查回自动回写日常巡查待办",
            }
            patrol_rows.append(row)
            case["patrol_id"] = next_id
            case["patrol_no"] = row["巡查编号"]

        row.update(values)
        if confirmed:
            row["status"] = STATUS_CONFIRMED
            row["pending"] = False
            row["abnormal"] = False
        elif row.get("status") == "草稿" and case.get("status") != STATUS_PENDING:
            row["status"] = "待确认"
            row["pending"] = True
        return row

    @staticmethod
    def _snapshot_with_evidence(
        case: dict[str, Any], evidence_rows: list[dict[str, Any]]
    ) -> dict[str, Any]:
        return {
            **case,
            "evidence_items": [
                item for item in evidence_rows if item.get("case_id") == case["id"]
            ],
        }


review_service = ReviewRecoveryService()
