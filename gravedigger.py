import os
import re
import time
import urllib.parse
import xml.etree.ElementTree as ET
from datetime import datetime, timezone, timedelta
import requests

BOT_TOKEN = os.environ["BOT_TOKEN"]
CHAT_ID = os.environ["CHAT_ID"]

# 只抓取最近 35 分钟内的新帖（配合每 30 分钟跑一次，防止重复推送）
LOOKBACK_MINUTES = 35

# Reddit 要求独特的 User-Agent 才能稳定放行 RSS
HEADERS = {
    "User-Agent": "python:software_gravedigger_radar:v1.0 (by /u/auto_radar_bot)"
}

# 6 个老外最爱发“软件坏了求替代品”的核心板块
SUBREDDITS = "software+chrome+chrome_extensions+productivity+SaaS+shopify"

# 高意图关键词（命中任意一个即触发）
KEYWORDS = [
    "alternative", "replacement", "stopped working", "no longer",
    "broken", "shut down", "shutting down", "discontinued",
    "dead", "manifest v3", "pay for", "willing to pay", "replace"
]

def translate_to_zh(text):
    """免费自动把英文标题翻成中文，方便手机一眼看懂"""
    try:
        url = (
            "https://translate.googleapis.com/translate_a/single"
            f"?client=gtx&sl=en&tl=zh-CN&dt=t&q={urllib.parse.quote(text)}"
        )
        r = requests.get(url, timeout=8)
        if r.status_code == 200:
            parts = r.json()[0]
            return "".join(p[0] for p in parts if p[0])
    except Exception:
        pass
    return "（自动翻译暂不可用，请看原文）"

def scan_reddit():
    url = f"https://www.reddit.com/r/{SUBREDDITS}/new.rss?limit=50"
    resp = requests.get(url, headers=HEADERS, timeout=15)

    if resp.status_code != 200:
        print(f"访问 Reddit RSS 失败，状态码: {resp.status_code}")
        return

    root = ET.fromstring(resp.content)
    ns = {"atom": "http://www.w3.org/2005/Atom"}
    entries = root.findall("atom:entry", ns)
    print(f"本次拉取最新帖子总数: {len(entries)}")

    now = datetime.now(timezone.utc)
    cutoff = now - timedelta(minutes=LOOKBACK_MINUTES)
    hit_count = 0

    for entry in entries:
        title_el = entry.find("atom:title", ns)
        link_el = entry.find("atom:link", ns)
        updated_el = entry.find("atom:updated", ns)

        if title_el is None or link_el is None or updated_el is None:
            continue

        title = title_el.text.strip()
        link = link_el.attrib.get("href", "")
        updated_str = updated_el.text.strip()

        # 解析发帖时间
        try:
            post_time = datetime.fromisoformat(updated_str.replace("Z", "+00:00"))
        except ValueError:
            continue

        if post_time < cutoff:
            continue

        title_lower = title.lower()
        matched = [kw for kw in KEYWORDS if kw in title_lower]
        if not matched:
            continue

        hit_count += 1
        zh_title = translate_to_zh(title)
        print(f"[命中] {title} -> {zh_title}")

        msg = (
            f"🪦 发现现成付费需求（软件掘墓雷达）\n\n"
            f"🇨🇳 中文：{zh_title}\n"
            f"🇬🇧 原文：{title}\n"
            f"🎯 命中词：{', '.join(matched)}\n\n"
            f"👉 直达原帖：\n{link}"
        )
        requests.post(
            f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage",
            json={"chat_id": CHAT_ID, "text": msg},
            timeout=10,
        )
        time.sleep(0.5)

    print(f"扫描完成，最近 {LOOKBACK_MINUTES} 分钟内共命中 {hit_count} 条高意图需求。")

if __name__ == "__main__":
    scan_reddit()
