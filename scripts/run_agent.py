import argparse
import datetime
import os
import pathlib
import requests

def create_github_issue(repo: str, token: str, title: str, body: str, labels: list[str] | None = None):
    if not repo or not token:
        return None

    headers = {
        "Authorization": f"Bearer {token}",
        "Accept": "application/vnd.github+json",
    }

    # 1. 先查現有 open issues，避免重複開單
    existing_resp = requests.get(
        f"https://api.github.com/repos/{repo}/issues?state=open&per_page=50",
        headers=headers,
        timeout=30,
    )
    if existing_resp.status_code == 200:
        for item in existing_resp.json():
            if "pull_request" not in item and item.get("title") == title:
                print(f"Issue already exists (#{item['number']}): {title}")
                return item

    # 2. 建立新 Issue
    payload = {"title": title, "body": body}
    if labels:
        payload["labels"] = labels

    resp = requests.post(
        f"https://api.github.com/repos/{repo}/issues",
        headers=headers,
        json=payload,
        timeout=30,
    )
    resp.raise_for_status()
    created = resp.json()
    print(f"Created issue #{created['number']}: {title}")
    return created

def load_text(path: str) -> str:
    p = pathlib.Path(path)
    return p.read_text(encoding="utf-8") if p.exists() else ""


def call_llm(system_prompt: str, user_prompt: str) -> str:
    api_key = os.getenv("LLM_API_KEY", "").strip()
    base_url = os.getenv("LLM_BASE_URL", "https://api.openai.com/v1").rstrip("/")
    model = os.getenv("LLM_MODEL", "gpt-4o-mini")

    if not api_key:
        return (
            "⚠️ 尚未設定 `LLM_API_KEY` Secret，目前以離線規則模式輸出摘要。\n\n"
            "請到 GitHub Repo `Settings -> Secrets and variables -> Actions` 新增 `LLM_API_KEY` 以啟用完整 AI Agent 分析。\n\n"
            f"### 系統收到的上下文摘要\n{user_prompt[:1200]}"
        )

    resp = requests.post(
        f"{base_url}/chat/completions",
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        },
        json={
            "model": model,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            "temperature": 0.2,
        },
        timeout=60,
    )
    resp.raise_for_status()
    return resp.json()["choices"][0]["message"]["content"]


def fetch_github_issues(repo: str, token: str):
    if not repo or not token:
        return []
    url = f"https://api.github.com/repos/{repo}/issues?state=open&per_page=30"
    resp = requests.get(
        url,
        headers={
            "Authorization": f"Bearer {token}",
            "Accept": "application/vnd.github+json",
        },
        timeout=30,
    )
    if resp.status_code != 200:
        return []
    return [i for i in resp.json() if "pull_request" not in i]


def fetch_single_issue(repo: str, token: str, number: int):
    url = f"https://api.github.com/repos/{repo}/issues/{number}"
    resp = requests.get(
        url,
        headers={
            "Authorization": f"Bearer {token}",
            "Accept": "application/vnd.github+json",
        },
        timeout=30,
    )
    resp.raise_for_status()
    return resp.json()


def post_issue_comment(repo: str, token: str, number: int, body: str):
    url = f"https://api.github.com/repos/{repo}/issues/{number}/comments"
    resp = requests.post(
        url,
        headers={
            "Authorization": f"Bearer {token}",
            "Accept": "application/vnd.github+json",
        },
        json={"body": body},
        timeout=30,
    )
    resp.raise_for_status()


def select_agent_for_issue(title: str, body: str, labels: list[str]) -> tuple[str, str]:
    text = f"{title} {body} {' '.join(labels)}".lower()
    if any(k in text for k in ["timing", "sta", "dft", "scan", "floorplan", "p&r", "ir drop", "workstream:be-dft"]):
        return "BE & DFT Agent", "agents/be_dft_agent.md"
    if any(k in text for k in ["dv", "coverage", "testbench", "uvm", "assertion", "workstream:dv"]):
        return "DV Agent", "agents/dv_agent.md"
    if any(k in text for k in ["bring-up", "silicon", "ate", "yield", "wafer", "workstream:post-si"]):
        return "Post-Silicon Agent", "agents/post_si_agent.md"
    return "FE / RTL Agent", "agents/fe_rtl_agent.md"


def run_daily_sync():
    repo = os.getenv("GITHUB_REPOSITORY", "")
    token = os.getenv("GITHUB_TOKEN", "")
    pm_prompt = load_text("agents/pm_agent.md")
    schedule = load_text("program/master_schedule.yaml")
    risks = load_text("program/risk_register.yaml")
    dv_status = load_text("program/dv/dv_status.yaml")
    be_status = load_text("program/be_dft/be_status.yaml")
    issues = fetch_github_issues(repo, token)

    issue_lines = "\n".join(
        [f"- #{i['number']} [{', '.join(l['name'] for l in i.get('labels', []))}] {i['title']}" for i in issues]
    ) or "- 目前無開啟中的 GitHub Issues"

    user_prompt = (
        "請產出今日的一人 Design House SoC Program 每日同步報告（Markdown 格式）：\n\n"
        f"## Master Schedule\n{schedule}\n\n"
        f"## Risk Register\n{risks}\n\n"
        f"## DV Status\n{dv_status}\n\n"
        f"## BE / DFT Status\n{be_status}\n\n"
        f"## Open GitHub Issues\n{issue_lines}\n"
    )
    report = call_llm(pm_prompt, user_prompt)
    today = datetime.date.today().isoformat()
    out_dir = pathlib.Path("program/gate_reports")
    out_dir.mkdir(parents=True, exist_ok=True)
    out_file = out_dir / f"daily_sync_{today}.md"
    out_file.write_text(f"# Daily PM Sync Report ({today})\n\n{report}\n", encoding="utf-8")
    print(f"Generated {out_file}")


def run_route_issue(issue_number: int):
    repo = os.getenv("GITHUB_REPOSITORY", "")
    token = os.getenv("GITHUB_TOKEN", "")
    issue = fetch_single_issue(repo, token, issue_number)
    title = issue.get("title", "")
    body = issue.get("body") or ""
    labels = [l["name"] for l in issue.get("labels", [])]

    agent_name, agent_path = select_agent_for_issue(title, body, labels)
    agent_prompt = load_text(agent_path)
    schedule = load_text("program/master_schedule.yaml")

    user_prompt = (
        "有一張新的跨工作流 Issue 需要你協助分流與提出處理方案：\n"
        f"- **Issue #{issue_number}**: {title}\n"
        f"- **Labels**: {', '.join(labels) if labels else 'None'}\n"
        f"- **內容**:\n{body}\n\n"
        "請根據以下專案里程碑評估影響，並給出：(1) 根因與初步分析、(2) 交接給其他工作流的檢查項、(3) 建議的下一步行動。\n"
        f"{schedule}\n"
    )
    reply = call_llm(agent_prompt, user_prompt)
    comment_body = f"### 🤖 {agent_name} 自動分析與交接建議\n\n{reply}"
    post_issue_comment(repo, token, issue_number, comment_body)
    print(f"Commented on issue #{issue_number} via {agent_name}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--mode", required=True, choices=["daily_sync", "route_issue"])
    parser.add_argument("--issue-number", type=int, default=0)
    args = parser.parse_args()

    if args.mode == "daily_sync":
        run_daily_sync()
    elif args.mode == "route_issue":
        run_route_issue(args.issue_number)
