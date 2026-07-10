# 美股信号复盘机器人 (US Stock Signal Bot)

**[English](README.md) | 简体中文**

一个每天定时运行的美股复盘工具：拉行情数据 → 用 5 个技术指标投票算买卖信号 → 抓当日真实财经新闻 → 交给 Claude 做**分析师级别的深度解读** → 自动发到你的 Slack 频道。

它的定位是「辅助决策的美股晨报 / 盘中速报」，**不是自动交易，不构成投资建议**。

## 它长什么样

每天你会在 Slack 收到一份结构化报告，包含：

- 🚦 **信号总览**：哪些票买入 / 卖出 / 观望
- ⚠️ **策略提醒**：加仓区、对冲时机等（基于你自己的方法论）
- 📈 **重点个股解读**：每只有信号的票配一句"结论 + 人话解读 + 判断"
- 🌐 **热点解读**：3-5 条与信号最相关的真实新闻，**每条带可点原文链接**
- 🔎 **跨信号矛盾分析**：指出指标之间、指标与新闻之间的矛盾并给出倾向判断
- 📋 **完整信号表**

👉 完整样例见 [docs/sample-report.md](docs/sample-report.md)。

## 工作原理

```
定时器（launchd / cron）
      ↓ 每天到点触发
run_brief.sh  ── 叫醒 Claude Code（命令行版）
      ↓
1. fetch_and_analyze.py   拉行情 + 算 5 指标投票信号 → reports/report_*.json
2. fetch_news.py          抓每只重点股 + 宏观主题的真实新闻 → reports/news_*.json
3. Claude 读这两份数据 + 联网补充 → 按 run_report.md 的要求写成分析报告
4. send_slack.py          以 bot 身份发到你的 Slack 频道
```

**信号是怎么算的**：5 个技术指标各投一票（50 日均线、200 日均线、布林带、RSI、随机指标），
≥3 票看多=买入，≥3 票看空=卖出，否则观望。再叠加资金流（MFI+OBV）和恐慌指标（VIX 代理 ETF）。

**分析为什么好**：报告的深度解读交给 Claude 完成，`run_report.md` 里写明了"要当分析师而非信号翻译机"的要求，
并有"只讲真实数据、不编造"的底线约束。用越强的模型效果越好。

## 需要准备什么

| 项 | 说明 | 费用 |
|---|---|---|
| Python 3 | 跑数据脚本 | 免费 |
| [Twelve Data](https://twelvedata.com) API key | 行情数据源 | 有免费档 |
| Slack App + Bot Token | 发报告到 Slack | 免费 |
| [Claude Code](https://claude.com/claude-code) | 命令行版 Claude，负责分析写报告 | 按用量 |

## 快速上手

```bash
# 1. 克隆项目
git clone <你的仓库地址>
cd us-stock-signal-bot

# 2. 安装 Python 依赖
pip install -r requirements.txt

# 3. 配置密钥：复制模板，填入你自己的 key
cp .env.example .env
# 然后用编辑器打开 .env，填 3 个值（见文件内注释）

# 4. 先手动跑一次数据脚本，确认能拿到数据
python3 fetch_and_analyze.py
python3 fetch_news.py

# 5. 让 Claude Code 跑完整流程（需已安装并登录 Claude Code）
bash run_brief.sh 盘后
```

跑通后，用系统定时器每天自动触发（下面「定时运行」一节）。

## 配置

- **改监控名单**：编辑 [`watchlist.json`](watchlist.json)，按板块增删股票代码。
- **改信号阈值**：编辑 [`signal_rules.json`](signal_rules.json)，调均线周期、投票门槛、方法论阈值等。
- **改分析口径**：编辑 [`run_report.md`](run_report.md)，这是给 Claude 的"运行手册"，报告的风格和深度都由它决定。

## 定时运行

**macOS（launchd）**：写一个 `.plist` 放到 `~/Library/LaunchAgents/`，用 `StartCalendarInterval` 设时间，
调用 `run_brief.sh`。⚠️ macOS 隐私保护：若脚本放在 `Documents/Desktop/Downloads` 会被拦
（报 `Operation not permitted`），把脚本放到不受保护的目录（如 `~/.local/`），脚本内部再 cd 进项目。

**Linux（cron）**：
```
0 11 * * 1-5  /path/to/run_brief.sh 盘后    # 周一到周五 11:00 跑盘后复盘
```

## 目录结构

```
fetch_and_analyze.py   拉行情 + 算 5 指标信号（纯逻辑，可测试）
fetch_news.py          抓真实财经新闻（Yahoo Finance / Google News RSS，免费无需 key）
send_slack.py          发消息到 Slack
test_analyze.py        单元测试（pytest）
signal_rules.json      信号阈值配置
watchlist.json         监控股票名单
run_report.md          给 Claude 的运行手册（分析要求、报告格式）
run_brief.sh           定时任务入口脚本
.env.example           配置模板（复制成 .env 填自己的值）
```

## 运行测试

```bash
python3 -m pytest test_analyze.py -q
```

## 免责声明

本项目仅用于技术学习和辅助信息整理，**所有输出不构成任何投资建议**。据此操作的盈亏风险由使用者自行承担。数据来源第三方，不保证准确、及时或完整。

## License

[MIT](LICENSE)
