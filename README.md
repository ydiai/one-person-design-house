# One-Person Design House — Multi-Agent SoC Program (GitHub Actions)

這是一套專為「一人 Design House」設計的 **SoC / ASIC 專案多代理協作架構**，直接透過 **GitHub Actions + GitHub Issues** 運作。

## 專案結構

```text
├── .github/workflows/
│   ├── daily-pm-sync.yml        # 每日排程 + 手動觸發：PM Agent 彙整進度、阻塞與風險
│   ├── issue-router.yml         # Issue 建立/更新時：自動依據標籤與內容路由給對應 Agent
│   └── gate-audit.yml           # 手動或 PR 觸發：執行 Gate 1~4 關卡查核與報告產出
├── agents/                      # 五大專業 Agent System Prompts 與交接規範
│   ├── pm_agent.md
│   ├── fe_rtl_agent.md
│   ├── dv_agent.md
│   ├── be_dft_agent.md
│   └── post_si_agent.md
├── scripts/
│   ├── run_agent.py             # 呼叫 LLM API（支援 OpenAI 相容端點 / Gemini）執行 Agent 任務
│   └── gate_audit.py            # 檢查四道 Gate 證據清單並產出 Markdown 審查報告
└── program/                     # 單一 SoC Program 工作區（Single Source of Truth）
    ├── master_schedule.yaml     # 共用里程碑時程與相依性
    ├── risk_register.yaml       # 跨工作流風險登錄表
    ├── spec/                    # 規格書與 Register Map
    ├── rtl/                     # RTL 設計檔案
    ├── dv/                      # 驗證計畫、Coverage 與模擬 Log 摘要
    ├── be_dft/                  # 合成、Timing、DFT 報告摘要
    ├── post_si/                 # Bring-up、ATE 與良率回饋
    └── gate_reports/            # 自動產出的 Gate Audit 報告
```

## 快速部署步驟

1. 將此壓縮檔解壓縮並推送至你的 GitHub Repository。
2. 到 GitHub Repo 的 **Settings → Secrets and variables → Actions** 新增 Secret：
   - `LLM_API_KEY`：你的 LLM API Key（支援 OpenAI API 或任何 OpenAI 相容端點，如 Gemini OpenAI endpoint）。
   - （選填）在 **Variables** 新增 `LLM_BASE_URL`（預設為 `https://api.openai.com/v1`）與 `LLM_MODEL`（預設為 `gpt-4o-mini`）。
3. 到 GitHub Repo 的 **Issues → Labels** 建立建議標籤：`workstream:fe`、`workstream:dv`、`workstream:be-dft`、`workstream:analog`、`workstream:post-si`、`blocker`、`gate-audit`。
4. 測試運作：
   - 開一張標題為 `[DV->RTL] AXI burst read hang` 的 Issue 並加上 `workstream:fe` 標籤，`issue-router.yml` 會自動觸發對應 Agent 分析並回覆處理建議與交接檢查。
   - 到 **Actions → Gate Audit** 手動執行，選擇 `gate_1_spec_freeze` ~ `gate_4_tapeout` 即可產出關卡審查報告。
