import argparse
import datetime
import pathlib
import yaml
from run_agent import call_llm, load_text


GATE_CRITERIA = {
    "gate_1_spec_freeze": [
        "架構規格與 Register Map 已建立（program/spec/soc_spec_summary.md 存在且非空）",
        "Analog / PLL / PMIC 關鍵電氣與介面規格無未受控的高風險阻塞",
        "Master Schedule 目標時程已定義",
    ],
    "gate_2_rtl_freeze": [
        "DV Functional Coverage >= 90%",
        "Open P0 Bugs == 0 且 Open P1 Bugs == 0",
        "RTL 核心模組與 DFT 架構介面已凍結",
    ],
    "gate_3_netlist_freeze": [
        "Synthesis 已完成且無嚴重錯誤",
        "DFT Scan Chain 已插入",
        "Worst Negative Slack (WNS) >= -0.05 ns",
    ],
    "gate_4_tapeout": [
        "DRC / LVS Sign-off 通過",
        "WNS >= 0.0 ns",
        "Post-silicon Bring-up 與 ATE 測試計畫已就緒",
    ],
}


def evaluate_automated_checks(gate: str) -> list[str]:
    spec_ok = pathlib.Path("program/spec/soc_spec_summary.md").exists()
    dv = yaml.safe_load(load_text("program/dv/dv_status.yaml")) or {}
    be = yaml.safe_load(load_text("program/be_dft/be_status.yaml")) or {}
    post = yaml.safe_load(load_text("program/post_si/post_si_plan.yaml")) or {}
    risks = (yaml.safe_load(load_text("program/risk_register.yaml")) or {}).get("risks", [])

    high_open_risks = [r for r in risks if r.get("severity") == "High" and r.get("status") == "Open"]

    results = []
    if gate == "gate_1_spec_freeze":
        results.append(f"- [{'PASS' if spec_ok else 'FAIL'}] 規格文件存在性檢查")
        results.append(f"- [{'HOLD' if high_open_risks else 'PASS'}] 高風險未關閉項目數：{len(high_open_risks)}")
    elif gate == "gate_2_rtl_freeze":
        cov = dv.get("functional_coverage", 0)
        p0 = dv.get("open_p0_bugs", 99)
        p1 = dv.get("open_p1_bugs", 99)
        results.append(f"- [{'PASS' if cov >= 90 else 'FAIL'}] Functional Coverage = {cov}% (門檻 >= 90%)")
        results.append(f"- [{'PASS' if p0 == 0 and p1 == 0 else 'FAIL'}] Open Bugs: P0={p0}, P1={p1}")
    elif gate == "gate_3_netlist_freeze":
        syn = be.get("synthesis_clean", False)
        dft = be.get("dft_scan_inserted", False)
        wns = be.get("worst_negative_slack_ns", -99.0)
        results.append(f"- [{'PASS' if syn else 'FAIL'}] Synthesis Clean = {syn}")
        results.append(f"- [{'PASS' if dft else 'FAIL'}] DFT Scan Inserted = {dft}")
        results.append(f"- [{'PASS' if wns >= -0.05 else 'FAIL'}] WNS = {wns} ns (門檻 >= -0.05 ns)")
    elif gate == "gate_4_tapeout":
        drc = be.get("drc_lvs_status", "Unknown")
        wns = be.get("worst_negative_slack_ns", -99.0)
        ate = post.get("ate_vector_plan_ready", False)
        results.append(f"- [{'PASS' if drc == 'Clean' else 'FAIL'}] DRC/LVS = {drc}")
        results.append(f"- [{'PASS' if wns >= 0 else 'FAIL'}] Sign-off WNS = {wns} ns")
        results.append(f"- [{'PASS' if ate else 'FAIL'}] ATE Test Plan Ready = {ate}")
    return results


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--gate", required=True, choices=list(GATE_CRITERIA.keys()))
    args = parser.parse_args()

    auto_checks = "\n".join(evaluate_automated_checks(args.gate))
    criteria_text = "\n".join([f"- {c}" for c in GATE_CRITERIA[args.gate]])
    pm_prompt = load_text("agents/pm_agent.md")

    user_prompt = (
        f"請針對 `{args.gate}` 產出正式的 C03 擴充版 Gate Audit 審查報告，並給出明確的最終判定（PASS / CONDITIONAL PASS / HOLD）與解鎖條件。\n\n"
        f"### 關卡標準\n{criteria_text}\n\n"
        f"### 自動化指標檢查結果\n{auto_checks}\n\n"
        f"### 風險登錄表\n{load_text('program/risk_register.yaml')}\n"
    )
    ai_review = call_llm(pm_prompt, user_prompt)
    today = datetime.date.today().isoformat()
    out_dir = pathlib.Path("program/gate_reports")
    out_dir.mkdir(parents=True, exist_ok=True)
    out_file = out_dir / f"{args.gate}_{today}.md"
    content = (
        f"# Gate Audit Report: {args.gate} ({today})\n\n"
        f"## 自動化指標檢查\n{auto_checks}\n\n"
        f"## PM Agent 關卡判定與建議\n{ai_review}\n"
    )
    out_file.write_text(content, encoding="utf-8")
    print(f"Generated {out_file}")


if __name__ == "__main__":
    main()
