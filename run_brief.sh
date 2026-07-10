#!/bin/bash
# 定时任务入口：叫醒 Claude Code 跑一次美股信号报告并自动发 Slack。
# 用法：run_brief.sh 盘后    或    run_brief.sh 盘中
#
# 部署提示：
#   1. APP_DIR 默认取脚本所在目录；若把脚本放在别处，改成项目的绝对路径。
#   2. 确认 claude 命令能被找到（用 `which claude` 查，必要时把它的目录加进下面的 PATH）。
#   3. macOS 用 launchd、Linux 用 cron 定时调用本脚本（见 README）。
#   4. macOS 若定时任务报 "Operation not permitted"，把脚本放到不受隐私保护的目录
#      （不要放 Documents/Desktop/Downloads），脚本内部再 cd 进项目目录。
set -u

APP_DIR="$(cd "$(dirname "$0")" && pwd)"
LOG="$APP_DIR/reports/cron.log"
SESSION="${1:-盘后}"   # 时段：盘后 / 盘中 / 盘前，默认盘后

mkdir -p "$APP_DIR/reports"
cd "$APP_DIR" 2>/dev/null || { echo "[$(date '+%F %T')] 进不去 $APP_DIR" >> "$LOG"; exit 1; }

# 让 claude、python3 等命令能被找到（按你的机器调整）
export PATH="$HOME/.toolbox/bin:/usr/local/bin:/opt/homebrew/bin:$PATH"

echo "[$(date '+%F %T')] === 定时触发，时段=$SESSION ===" >> "$LOG"

# 叫醒 Claude Code 跑完整流程并自动发 Slack。
# 指令写成"角色+目标+底线"，具体步骤交给 run_report.md（过度规定步骤反而降低质量）。
claude -p \
  "你是一名私人美股分析师，现在是「$SESSION」时段的定时复盘。目标：产出一份既有硬数据、又有真新闻、更有你作为分析师判断的报告，发到 Slack 频道。

操作规范见 $APP_DIR/run_report.md，请完整读一遍再执行——尤其是「深度分析要求」那一节，那是这份报告的价值所在。核心动作：跑 fetch_and_analyze.py 拿数据 → 跑 fetch_news.py 拿真新闻 → 读最新的两个 JSON → 需要时联网补充 → 按格式组装报告（每条新闻带真实链接）→ 用 send_slack.py 以 bot 身份发出 → 文本存一份到 reports/。

底线：全程无人值守，直接发出，不要停下来问我；只讲能对应到真实数据/真新闻的内容，不确定就如实标注，绝不编造数字、新闻或链接。这份任务可能要跑几分钟，慢一点没关系，把分析做扎实比快更重要。" \
  --dangerously-skip-permissions \
  >> "$LOG" 2>&1

code=$?
echo "[$(date '+%F %T')] === 结束，exit=$code ===" >> "$LOG"
exit $code
