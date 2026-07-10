"""美股新闻保底抓取：给每只重点股抓 Yahoo Finance 头条 + 大盘宏观新闻。

目的：不再让 Claude"临场裸搜"，而是先固定抓一批真实新闻（带标题/来源/链接/时间），
存成 JSON 当原始素材，Claude 在这个保底素材上做解读，确保每份报告都有料、可溯源。

数据源全部免费、无需 key：
  - 个股：Yahoo Finance 新闻 RSS（feeds.finance.yahoo.com）
  - 宏观：Google News RSS（news.google.com）

用法：
  python3 fetch_news.py            # 抓全部，存到 reports/news_<时间>.json
"""
import os
import json
import time
import urllib.request
import urllib.parse
import xml.etree.ElementTree as ET
from datetime import datetime, timezone, timedelta

BASE = os.path.dirname(os.path.abspath(__file__))

# 重点股：抓个股新闻的名单（比全 watchlist 精简，聚焦有信号/领头的）。
# 运行时会用 watchlist.json 的 leaders + 有信号的股票动态补充，这里是保底基础名单。
CORE_SYMBOLS = ["NVDA", "TSLA", "MSFT", "AVGO", "TSM", "AAPL", "MU", "AMD", "GOOGL", "META", "AMZN"]

# 宏观主题：抓大盘/行业级别新闻的关键词
MACRO_TOPICS = {
    "美股大盘": "US stock market today",
    "美联储利率": "Federal Reserve interest rates",
    "AI芯片": "AI chips semiconductor",
    "内存存储": "memory chip prices DRAM",
}


def _fetch(url: str, retries: int = 3) -> str:
    """抓一个 URL，失败自动重试（应对偶发的 SSL 握手超时）。"""
    last_err = None
    for attempt in range(retries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req, timeout=20) as r:
                return r.read().decode("utf-8", "ignore")
        except Exception as e:
            last_err = e
            time.sleep(1.5 * (attempt + 1))  # 逐次拉长等待
    raise last_err


def _parse_items(xml_text: str, limit: int) -> list:
    """从 RSS XML 里解析出新闻条目（标题/链接/来源/时间）。"""
    out = []
    try:
        root = ET.fromstring(xml_text)
    except ET.ParseError:
        return out
    for it in root.findall(".//item")[:limit]:
        title = (it.findtext("title") or "").strip()
        link = (it.findtext("link") or "").strip()
        pub = (it.findtext("pubDate") or "").strip()
        # Google News 的来源在 <source> 标签里；Yahoo 无则留空
        src_el = it.find("source")
        source = (src_el.text or "").strip() if src_el is not None else ""
        if title:
            out.append({"title": title, "link": link, "source": source, "pub": pub[:22]})
    return out


def fetch_stock_news(symbol: str, limit: int = 4) -> list:
    """抓单只股票的 Yahoo Finance 新闻头条。"""
    url = f"https://feeds.finance.yahoo.com/rss/2.0/headline?s={symbol}&region=US&lang=en-US"
    try:
        return _parse_items(_fetch(url), limit)
    except Exception as e:
        return [{"error": str(e)[:80]}]


def fetch_macro_news(query: str, limit: int = 4) -> list:
    """抓某个宏观主题的 Google News 头条。"""
    q = urllib.parse.quote(query)
    url = f"https://news.google.com/rss/search?q={q}&hl=en-US&gl=US&ceid=US:en"
    try:
        return _parse_items(_fetch(url), limit)
    except Exception as e:
        return [{"error": str(e)[:80]}]


def collect_news(extra_symbols=None) -> dict:
    """抓全部新闻，返回结构化 dict。extra_symbols 可传入当日有信号的股票以补充。"""
    symbols = list(dict.fromkeys(CORE_SYMBOLS + (extra_symbols or [])))  # 去重保序

    stock_news = {}
    for sym in symbols:
        stock_news[sym] = fetch_stock_news(sym)
        time.sleep(0.4)  # 温和抓取，别被限流

    macro_news = {}
    for label, query in MACRO_TOPICS.items():
        macro_news[label] = fetch_macro_news(query)
        time.sleep(0.4)

    bj = datetime.now(timezone(timedelta(hours=8))).strftime("%Y-%m-%d %H:%M")
    return {
        "generated_bj": bj,
        "stock_news": stock_news,
        "macro_news": macro_news,
    }


if __name__ == "__main__":
    rep = collect_news()
    os.makedirs(os.path.join(BASE, "reports"), exist_ok=True)
    stamp = rep["generated_bj"].replace(" ", "_").replace(":", "")
    path = os.path.join(BASE, "reports", f"news_{stamp}.json")
    json.dump(rep, open(path, "w"), ensure_ascii=False, indent=2)

    # 统计抓取情况，方便日志排查
    total = sum(len([n for n in v if "error" not in n]) for v in rep["stock_news"].values())
    total += sum(len([n for n in v if "error" not in n]) for v in rep["macro_news"].values())
    errs = [s for s, v in rep["stock_news"].items() if v and "error" in v[0]]
    print(f"新闻素材已生成: {path}")
    print(f"共抓到 {total} 条真实新闻（{len(rep['stock_news'])} 只个股 + {len(rep['macro_news'])} 个宏观主题）")
    if errs:
        print(f"⚠️ 抓取失败的个股: {errs}")
