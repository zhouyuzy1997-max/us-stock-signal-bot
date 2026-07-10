"""用 Slack bot token 向指定频道发消息。

读取同目录 .env 里的 SLACK_BOT_TOKEN（以 bot 名义发送）和 SLACK_CHANNEL（目标频道 ID）。
所有报告统一通过这里发，确保发送者显示为 bot。

用法（命令行）：
  python3 send_slack.py "消息内容"
  echo "消息内容" | python3 send_slack.py -        # 从标准输入读（适合长消息）

用法（被其它脚本导入）：
  from send_slack import send_slack
  send_slack("内容")
"""
import os
import sys
import json
import urllib.request
import urllib.parse

BASE = os.path.dirname(os.path.abspath(__file__))


def _load_env(key: str, required: bool = True) -> str:
    """从同目录 .env 读一个配置项。"""
    env = os.path.join(BASE, ".env")
    if os.path.exists(env):
        for line in open(env):
            if line.startswith(key + "="):
                return line.strip().split("=", 1)[1]
    if required:
        raise RuntimeError(f"未找到 {key}，请检查 .env（可参考 .env.example）")
    return ""


DEFAULT_CHANNEL = _load_env("SLACK_CHANNEL", required=False)  # 目标频道 ID，如 C0XXXXXXX


def send_slack(text: str, channel: str = None) -> dict:
    """以 bot 名义发一条消息，返回 Slack API 的响应 dict。"""
    token = _load_env("SLACK_BOT_TOKEN")
    channel = channel or DEFAULT_CHANNEL
    if not channel:
        raise RuntimeError("未指定频道：请在 .env 里设 SLACK_CHANNEL，或调用时传 channel 参数")
    data = urllib.parse.urlencode({
        "channel": channel,
        "text": text,
        "unfurl_links": "false",
        "unfurl_media": "false",
    }).encode()
    req = urllib.request.Request(
        "https://slack.com/api/chat.postMessage",
        data=data,
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/x-www-form-urlencoded",
        },
    )
    with urllib.request.urlopen(req, timeout=20) as r:
        resp = json.loads(r.read().decode())
    if not resp.get("ok"):
        raise RuntimeError(f"Slack 发送失败: {resp.get('error')}")
    return resp


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("用法: python3 send_slack.py \"消息\"  或  echo 内容 | python3 send_slack.py -")
        sys.exit(1)
    msg = sys.stdin.read() if sys.argv[1] == "-" else sys.argv[1]
    resp = send_slack(msg)
    print(f"✅ 已发送 (ts={resp.get('ts')})")
