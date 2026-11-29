"""入库检测依据综合测试：统一核对入口、当次证据留存与仓储回查复核。

验收路径：
1. 先用已有通过及未通过的案例核对质量检测与成品仓储两端的原判定结果与回执；
2. 再让同一灌装的第二份报告签发与第一次入库交错，核验当次证据被记录，
   且从仓储回查能复核出同一组证据，不出现跨组混合结果。
"""

from app.services import service_for
from app.services.inbound_evidence import collect_fill_evidence, inbound_evidence_for


def _new_confirmed_filling() -> dict:
    """登记并确认一个全新的灌装批次（承接已确认的调配批次1）。"""
    fill_svc = service_for("filling_line")
    entry, missing = fill_svc.create_entry({
        "瓶型规格": "500g六角玻璃瓶", "灌装量": "500g±2g", "封口方式": "旋盖",
        "关联调配批次": 1,
    })
    assert entry is not None, f"灌装批次登记失败: {missing}"
    entry, msg = fill_svc.run_action(entry["id"], "确认灌装")
    assert entry is not None, f"灌装批次确认失败: {msg}"
    return entry


def _new_label(fill_id: int, name: str = "测试蜂蜜") -> dict:
    label_svc = service_for("label_design")
    entry, missing = label_svc.create_entry({
        "产品名称": name, "配料表": "蜂蜜（100%）", "营养成分": "碳水化合物82g",
        "关联灌装批次": fill_id,
    })
    assert entry is not None, f"标签登记失败: {missing}"
    return entry


def _new_report(fill_id: int, value: str = "水分17%") -> dict:
    qc_svc = service_for("quality_lab")
    entry, missing = qc_svc.create_entry({
        "检测项目": "水分", "标准限值": "水分≤20%", "实测数值": value,
        "关联灌装批次": fill_id,
    })
    assert entry is not None, f"检测报告登记失败: {missing}"
    return entry


def _new_inbound(fill_id: int) -> dict:
    wh_svc = service_for("warehouse_honey")
    entry, missing = wh_svc.create_entry({
        "入库温度": "22°C", "入库湿度": "55%RH", "存放区域": "A区",
        "关联灌装批次": fill_id,
    })
    assert entry is not None, f"仓储记录登记失败: {missing}"
    return entry


class TestOriginalResultsUnchanged:
    """既有通过及未通过案例：两端原判定结果与回执保持不变"""

    def test_quality_lab_pass_case_unchanged(self):
        """通过案例：有已确认标签的灌装批次可登记并签发报告，回执不变"""
        qc_svc = service_for("quality_lab")

        report, missing = qc_svc.create_entry({
            "检测项目": "水分", "标准限值": "水分≤20%", "实测数值": "水分17%",
            "关联灌装批次": 1,
        })
        assert report is not None, f"有已确认标签时应可登记检测报告: {missing}"

        report, msg = qc_svc.run_action(report["id"], "签发报告")
        assert report is not None and report["status"] == "已确认"
        assert msg == "检测报告已签发报告"

    def test_warehouse_pass_case_unchanged(self):
        """通过案例：质检通过的灌装批次可入库，回执格式与判定结果不变"""
        wh_svc = service_for("warehouse_honey")

        inbound, missing = wh_svc.create_entry({
            "入库温度": "21°C", "入库湿度": "52%RH", "存放区域": "B区",
            "关联灌装批次": 2,
        })
        assert inbound is not None, f"质检通过批次应可登记入库: {missing}"

        inbound, msg = wh_svc.run_action(inbound["id"], "登记入库")
        assert inbound is not None and inbound["status"] == "已确认"
        assert msg == "仓储记录已登记入库"
        # 既有字段保持原样
        assert inbound["关联灌装批次"] == 2
        assert inbound["存放区域"] == "B区"

    def test_quality_lab_fail_cases_unchanged(self):
        """未通过案例：无标签/标签未审核时，登记与签发的原回执不变"""
        qc_svc = service_for("quality_lab")

        # 灌装批次不存在
        entry, missing = qc_svc.create_entry({
            "检测项目": "水分", "标准限值": "水分≤20%", "实测数值": "水分17%",
            "关联灌装批次": 99999,
        })
        assert entry is None and "99999" in missing[0]

        # 灌装批次已确认但尚未提交标签审核
        filling = _new_confirmed_filling()
        entry, missing = qc_svc.create_entry({
            "检测项目": "水分", "标准限值": "水分≤20%", "实测数值": "水分17%",
            "关联灌装批次": filling["id"],
        })
        assert entry is None and "尚未提交标签审核" in missing[0]

        # 标签仅草稿未审核通过时，签发报告仍被拒
        _new_label(filling["id"])
        report = _new_report(filling["id"])
        entry, msg = qc_svc.run_action(report["id"], "签发报告")
        assert entry is None and "标签尚未审核通过" in msg

    def test_warehouse_fail_cases_unchanged(self):
        """未通过案例：无报告/报告未通过时，入库的原回执不变"""
        wh_svc = service_for("warehouse_honey")

        # 灌装批次不存在
        entry, missing = wh_svc.create_entry({
            "入库温度": "22°C", "入库湿度": "55%RH", "存放区域": "A区",
            "关联灌装批次": 99999,
        })
        assert entry is None and "99999" in missing[0]

        # 灌装批次已确认但尚未完成质量检测
        filling = _new_confirmed_filling()
        inbound = _new_inbound(filling["id"])
        entry, msg = wh_svc.run_action(inbound["id"], "登记入库")
        assert entry is None and "尚未完成质量检测" in msg

        # 报告已登记但尚未通过（草稿），入库仍被拒
        _new_label(filling["id"])
        _new_report(filling["id"])
        entry, msg = wh_svc.run_action(inbound["id"], "登记入库")
        assert entry is None and "尚未通过" in msg


class TestUnifiedEvidenceEntry:
    """统一核对入口：同一灌装批次的整组证据一次取齐"""

    def test_collect_fill_evidence_single_consistent_set(self):
        """统一入口一次取齐当前灌装、当次标签与实际放行报告"""
        evidence = collect_fill_evidence(2)

        assert evidence.filling is not None and evidence.filling["id"] == 2
        assert evidence.confirmed_label is not None
        assert evidence.confirmed_label["id"] == 2
        assert evidence.confirmed_label["关联灌装批次"] == 2
        assert evidence.confirmed_report is not None
        assert evidence.confirmed_report["id"] == 2
        assert evidence.confirmed_report["关联灌装批次"] == 2

        snapshot = evidence.snapshot()
        assert snapshot["关联灌装批次"] == 2
        assert snapshot["灌装批次"]["id"] == 2
        assert snapshot["当次校验标签"]["id"] == 2
        assert snapshot["实际放行报告"]["id"] == 2

    def test_inbound_receipt_carries_evidence_links(self):
        """确认入库的原判定回执上关联实际放行报告、当前灌装与当次校验标签"""
        wh_svc = service_for("warehouse_honey")

        inbound = _new_inbound(2)
        inbound, msg = wh_svc.run_action(inbound["id"], "登记入库")
        assert inbound is not None and msg == "仓储记录已登记入库"

        # 回执上可直接核对当次证据：放行报告2、当次标签2、当前灌装2
        assert inbound["放行检测报告"] == 2
        assert inbound["当次校验标签"] == 2
        assert inbound["关联灌装批次"] == 2
        assert str(inbound["检测依据"]).startswith("EVID-")

        # 从仓储回查同一组证据
        evidence = wh_svc.inbound_evidence(inbound["id"])
        assert evidence is not None
        assert evidence["依据编号"] == inbound["检测依据"]
        assert evidence["仓储记录id"] == inbound["id"]
        assert evidence["放行检测报告"] == 2
        assert evidence["当次校验标签"] == 2


class TestInterleavedSecondReport:
    """同一灌装的第二份报告签发与第一次入库交错：当次证据可复核"""

    def test_inbound_evidence_is_the_set_checked_at_that_time(self):
        qc_svc = service_for("quality_lab")
        label_svc = service_for("label_design")
        wh_svc = service_for("warehouse_honey")

        # 同一灌装批次：第一份标签与第一份报告均已确认
        filling = _new_confirmed_filling()
        fill_id = filling["id"]
        label_a = _new_label(fill_id, name="太行山洋槐蜂蜜")
        label_a, _ = label_svc.run_action(label_a["id"], "审核标签")
        assert label_a["status"] == "已确认"
        report_a = _new_report(fill_id, value="水分17%")
        report_a, _ = qc_svc.run_action(report_a["id"], "签发报告")
        assert report_a["status"] == "已确认"

        # 检测员更正后一张报告相关的依据：第二份标签与第二份报告均为草稿
        label_b = _new_label(fill_id, name="太行山洋槐蜂蜜（更正版）")
        report_b = _new_report(fill_id, value="水分16.8%（更正）")
        assert label_b["status"] == "草稿" and report_b["status"] == "草稿"

        # 仓员同时办理第一次入库：应依据当次已放行的一组（报告A + 标签A）
        inbound1 = _new_inbound(fill_id)
        inbound1, msg = wh_svc.run_action(inbound1["id"], "登记入库")
        assert inbound1 is not None and msg == "仓储记录已登记入库"
        assert inbound1["放行检测报告"] == report_a["id"]
        assert inbound1["当次校验标签"] == label_a["id"]
        first_evid = inbound1["检测依据"]

        # 交错：检测员随后完成更正，第二份标签审核通过、第二份报告签发
        label_b, _ = label_svc.run_action(label_b["id"], "审核标签")
        report_b, _ = qc_svc.run_action(report_b["id"], "签发报告")
        assert label_b["status"] == "已确认" and report_b["status"] == "已确认"

        # 从仓储回查第一次入库：仍是当次查验的同一组证据，不混入后签发的报告B
        evidence = wh_svc.inbound_evidence(inbound1["id"])
        assert evidence is not None
        assert evidence["依据编号"] == first_evid
        assert evidence["关联灌装批次"] == fill_id
        assert evidence["放行检测报告"] == report_a["id"]
        assert evidence["当次校验标签"] == label_a["id"]
        snapshot = evidence["证据快照"]
        assert snapshot["灌装批次"]["id"] == fill_id
        assert snapshot["实际放行报告"]["id"] == report_a["id"]
        assert snapshot["实际放行报告"]["实测数值"] == "水分17%"
        assert snapshot["当次校验标签"]["id"] == label_a["id"]
        assert snapshot["当次校验标签"]["产品名称"] == "太行山洋槐蜂蜜"

        # 第二次入库：此时实际放行的是报告B，整组证据一起更新，不跨组混合
        inbound2 = _new_inbound(fill_id)
        inbound2, msg = wh_svc.run_action(inbound2["id"], "登记入库")
        assert inbound2 is not None and msg == "仓储记录已登记入库"
        assert inbound2["放行检测报告"] == report_b["id"]
        assert inbound2["当次校验标签"] == label_b["id"]
        assert inbound2["检测依据"] != first_evid

        evidence2 = wh_svc.inbound_evidence(inbound2["id"])
        assert evidence2["证据快照"]["实际放行报告"]["id"] == report_b["id"]
        assert evidence2["证据快照"]["当次校验标签"]["id"] == label_b["id"]

        # 第一次入库留存的证据组不受第二次办理影响
        again = wh_svc.inbound_evidence(inbound1["id"])
        assert again["放行检测报告"] == report_a["id"]
        assert again["当次校验标签"] == label_a["id"]
        assert again["证据快照"]["实际放行报告"]["id"] == report_a["id"]

    def test_evidence_lookup_by_module_level_entry(self):
        """统一核对入口也可按仓储记录 id 直接回查"""
        wh_svc = service_for("warehouse_honey")

        filling = _new_confirmed_filling()
        label = _new_label(filling["id"])
        label_svc = service_for("label_design")
        label_svc.run_action(label["id"], "审核标签")
        report = _new_report(filling["id"])
        qc_svc = service_for("quality_lab")
        qc_svc.run_action(report["id"], "签发报告")

        inbound = _new_inbound(filling["id"])
        inbound, _ = wh_svc.run_action(inbound["id"], "登记入库")

        evidence = inbound_evidence_for(inbound["id"])
        assert evidence is not None
        assert evidence["依据编号"] == inbound["检测依据"]
        assert evidence["放行检测报告"] == report["id"]
        assert evidence["当次校验标签"] == label["id"]

        # 未办理入库的仓储记录没有检测依据
        draft = _new_inbound(filling["id"])
        assert inbound_evidence_for(draft["id"]) is None
