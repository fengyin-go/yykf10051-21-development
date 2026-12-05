"""清疏复查查回场景的领域不变量测试。

每个用例使用独立临时 sqlite（通过替换 review 服务模块持有的 Store 单例），
不依赖运行中的服务，也不污染默认 runtime 数据库。
"""
from __future__ import annotations

import pytest

import app.services.review as review_mod
from app.services.drainage import DrainageService
from app.store import Store


@pytest.fixture
def review_env(tmp_path, monkeypatch):
    db_path = tmp_path / "review-test.sqlite3"
    monkeypatch.setenv("WORKBENCH_DB", str(db_path))
    fresh_store = Store()
    monkeypatch.setattr(review_mod, "store", fresh_store)
    return review_mod.review_service


class TestReviewRecoverySeed:
    def test_scenario_seeded(self, review_env):
        cases = review_env.list_cases()
        assert len(cases) == 2
        east = next(c for c in cases if c["id"] == 1)
        west = next(c for c in cases if c["id"] == 2)
        assert east["transfer_no"] == "ZB-J58-DONG-20261205-001"
        assert east["point_code"] == "PT-J58-E01"
        assert east["route"] == "沿河巡查线 R-07"
        assert east["status"] == "回复中断"
        assert east["lead_team"] == "东侧清疏二班"
        assert len(east["receipts"]) == 2
        assert west["transfer_no"] == "ZB-R07-XI-20261205-02"
        assert west["point_code"] == "PT-R07-K1268-W"
        assert west["status"] == "待办理"
        assert west["lead_team"] is None
        assert len(review_env.list_evidence()) == 5

        patrol = {r["id"]: r for r in review_env.list_patrol_todos()}
        assert patrol[4]["关联转办号"] == east["transfer_no"]
        assert patrol[5]["办理状态"] == "未办理"
        assert patrol[6]["办理状态"].startswith("凭据待辨认")


class TestRecover:
    def test_recover_by_east_credential_returns_original_transfer(self, review_env):
        result = review_env.recover({"credential": "J58东侧"})
        assert result["ok"] is True
        assert result["recovered"] is True
        case = result["case"]
        assert case["transfer_no"] == "ZB-J58-DONG-20261205-001"
        assert case["status"] == "待接续确认"
        assert case["lead_team"] == "东侧清疏二班"
        assert "未新建第二份" in result["message"]

    def test_recover_by_transfer_and_idempotency_key(self, review_env):
        r1 = review_env.recover({"transfer_no": "ZB-J58-DONG-20261205-001"})
        r2 = review_env.recover({"idempotency_key": "idem-j58e-east-team2-0936"})
        assert r1["case"]["id"] == r2["case"]["id"] == 1
        assert review_env.list_cases()[0]["recover_count"] == 2
        assert len(review_env.list_cases()) == 2

    def test_lead_is_first_delivered_not_first_photo(self, review_env):
        case = review_env.get_case(1)
        team1 = next(r for r in case["receipts"] if r["team"] == "东侧清疏一班")
        team2 = next(r for r in case["receipts"] if r["team"] == "东侧清疏二班")
        # 一班先拍摄
        assert team1["photo_taken_at"] < team2["photo_taken_at"]
        # 二班先恢复联网、首个实际送达
        assert team2["network_restored_at"] < team1["network_restored_at"]
        assert team2["delivery_order"] == 1
        assert team1["delivery_order"] == 2
        assert case["lead_receipt_no"] == team2["receipt_no"]
        # 一班材料以独立证据留存
        evidence = review_env.list_evidence(case_id=1)
        team1_ev = [e for e in evidence if e["team"] == "东侧清疏一班"]
        assert len(team1_ev) == 2
        assert all(e["status"] == "独立证据留存" for e in team1_ev)


class TestSubmitIdempotencyAndDedup:
    def test_seeded_idempotency_key_returns_original(self, review_env):
        result = review_env.submit_review({
            "idempotency_key": "idem-j58e-east-team2-0936",
            "team": "东侧清疏二班",
            "point_code": "PT-J58-E01",
            "evidence": [{"file_name": "dup.jpg"}],
        })
        assert result["ok"] is True
        assert result["duplicate"] is True
        assert result["created"] is False
        assert result["receipt"]["receipt_no"] == "HS-J58E-T2-01"
        east = review_env.get_case(1)
        assert len(east["receipts"]) == 2
        assert len(review_env.list_cases()) == 2

    def test_interrupted_submit_then_recover_same_transfer(self, review_env):
        submitted = review_env.submit_review({
            "point_code": "PT-NEW-FAULT-01",
            "route": "沿河巡查线 R-07",
            "facility_code": "J58",
            "side": "东侧",
            "team": "东侧清疏二班",
            "idempotency_key": "idem-fault-test-01",
            "interrupt_reply": True,
            "evidence": [{"file_name": "fault.jpg"}],
        })
        assert submitted["ok"] is True
        assert submitted["reply_interrupted"] is True
        new_id = submitted["case"]["id"]
        assert submitted["case"]["status"] == "回复中断"
        assert submitted["receipt"]["reply_state"] == "中断"

        recovered = review_env.recover({"idempotency_key": "idem-fault-test-01"})
        assert recovered["ok"] is True
        assert recovered["case"]["id"] == new_id
        assert recovered["case"]["transfer_no"] == submitted["case"]["transfer_no"]
        # 重试查回没有产生第二单 / 第二条回执
        case = review_env.get_case(new_id)
        assert len(case["receipts"]) == 1
        assert len(review_env.list_cases()) == 3

    def test_same_point_reuses_case_other_point_creates(self, review_env):
        common = {"route": "沿河巡查线 R-07", "team": "班组甲"}
        a = review_env.submit_review({**common, "point_code": "PT-R07-A",
                                      "idempotency_key": "idem-a-1",
                                      "evidence": [{"file_name": "a.jpg"}]})
        a_again = review_env.submit_review({**common, "point_code": "PT-R07-A",
                                            "idempotency_key": "idem-a-2",
                                            "evidence": [{"file_name": "a2.jpg"}]})
        b = review_env.submit_review({**common, "point_code": "PT-R07-B",
                                      "idempotency_key": "idem-b-1",
                                      "evidence": [{"file_name": "b.jpg"}]})
        assert a["case"]["id"] == a_again["case"]["id"]
        assert b["case"]["id"] != a["case"]["id"]
        assert b["case"]["transfer_no"] != a["case"]["transfer_no"]
        # 同点位第二条回执作为补传，不新建转办
        assert len(review_env.get_case(a["case"]["id"])["receipts"]) == 2
        assert len(review_env.list_cases()) == 4  # 种子2 + A + B

    def test_create_transfer_dedup_by_point(self, review_env):
        r1 = review_env.create_transfer({"title": "新点", "point_code": "PT-NEW-X"})
        r2 = review_env.create_transfer({"title": "新点", "point_code": "PT-NEW-X"})
        assert r1["ok"] and not r1.get("duplicate")
        assert r2["duplicate"] is True
        assert r2["case"]["id"] == r1["case"]["id"]


class TestContinueConfirmAndWriteback:
    def test_confirm_east_writes_patrol_and_is_idempotent(self, review_env):
        recovered = review_env.recover({"credential": "J58东侧"})
        result = review_env.continue_confirm(recovered["case"]["id"], operator="周明")
        assert result["ok"] is True
        assert result["case"]["status"] == "已确认"
        assert result["case"]["lead_team"] == "东侧清疏二班"

        patrol = {r["id"]: r for r in review_env.list_patrol_todos()}
        p4 = patrol[4]
        assert p4["status"] == "已确认"
        assert p4["关联转办号"] == "ZB-J58-DONG-20261205-001"
        assert p4["实际主办班组"] == "东侧清疏二班"
        assert "EV-J58E-T1-01" in p4["现场证据"]
        assert "EV-J58E-T2-01" in p4["现场证据"]

        again = review_env.continue_confirm(1)
        assert again["ok"] is True
        assert again.get("already_confirmed") is True
        assert len(review_env.get_case(1)["receipts"]) == 2

    def test_west_cannot_be_confirmed_before_review(self, review_env):
        result = review_env.continue_confirm(2)
        assert result["ok"] is False
        assert "不能接续确认" in result["message"]
        west = review_env.get_case(2)
        assert west["status"] == "待办理"
        patrol5 = next(r for r in review_env.list_patrol_todos() if r["id"] == 5)
        assert patrol5["status"] == "草稿"
        assert patrol5["办理状态"] == "未办理"

    def test_confirm_missing_case(self, review_env):
        result = review_env.continue_confirm(9999)
        assert result["ok"] is False


class TestUnidentifiedEvidence:
    def test_unidentified_evidence_stays_queryable_and_open(self, review_env):
        items = review_env.list_evidence(facility_identified=False)
        assert any(e["evidence_no"] == "EV-UNK-20261205-01" for e in items)
        unknown = next(e for e in items if e["evidence_no"] == "EV-UNK-20261205-01")
        assert unknown["status"] == "待辨认"
        assert unknown["case_id"] is None

        created = review_env.register_evidence({
            "file_name": "unknown2.jpg",
            "point_code": "PT-UNK-2",
            "location": "K20+000 井牌缺失",
            "facility_identified": False,
            "qualified": True,
        })
        assert created["ok"] is True
        ev = created["evidence"]
        assert ev["status"] == "待辨认"
        assert ev["case_id"] is None
        # 没有因为登记凭据而新建/确认任何转办
        assert all(c["status"] != "已确认" for c in review_env.list_cases())


class TestDrainageActionDispatch:
    def test_drainage_generic_actions(self, review_env):
        svc = DrainageService()
        entry, message = svc.run_action(4, "清疏复查查回")
        assert entry is not None
        assert entry["transfer_no"] == "ZB-J58-DONG-20261205-001"
        assert "ZB-J58-DONG-20261205-001" in message

        entry_west, msg_west = svc.run_action(5, "复查接续确认")
        assert entry_west is None
        assert "不能接续" in msg_west

        entry_missing, _ = svc.run_action(99999, "清疏复查查回")
        assert entry_missing is None

    def test_unknown_review_action_falls_back_to_state_machine(self, review_env):
        svc = DrainageService()
        entry, _ = svc.run_action(1, "设施确认")
        assert entry is not None
        assert entry["status"] == "已确认"


class TestResetDemo:
    def test_reset_restores_initial_scenario(self, review_env):
        review_env.continue_confirm(1)
        review_env.submit_review({
            "point_code": "PT-EXTRA", "team": "X",
            "idempotency_key": "idem-extra",
            "evidence": [{"file_name": "x.jpg"}],
        })
        assert len(review_env.list_cases()) == 3
        review_env.reset_demo()
        cases = review_env.list_cases()
        assert len(cases) == 2
        east = next(c for c in cases if c["id"] == 1)
        assert east["status"] == "回复中断"
        assert east.get("confirmed_at") is None
        patrol4 = next(r for r in review_env.list_patrol_todos() if r["id"] == 4)
        assert patrol4["办理状态"] == "回复中断·待查回接续"
        assert len(review_env.list_evidence()) == 5


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
