import os
import time
import urllib.parse
import xml.etree.ElementTree as ET
from datetime import datetime, timezone, timedelta
import requests

BOT_TOKEN = os.environ["BOT_TOKEN"]
CHAT_ID = os.environ["CHAT_ID"]

# 只抓取最近 35 分钟内的新帖（配合每 30 分钟跑一次，防重复）
LOOKBACK_MINUTES = 35

HEADERS = {
    "User-Agent": "Mozilla/5.0 (compatible; SoftwareGravedigger/1.0; +https://github.com/)"
}

# 改为逐个板块单独扫描，互不干扰
SUBREDDITS = [
    "software",
    "chrome",
    "productivity",
    "SaaS",
    "shopify",
    "Entrepreneur",
]

# 高意图关键词（命中任意一个即触发）
KEYWORDS = [
    "alternative", "replacement", "stopped working", "no longer",
    "broken", "shut down", "shutting down", "discontinued",
    "dead", "manifest v3", "pay for", "willing to pay", "replace"
]

def translate_to_zh(text):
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

def scan_subreddit(sub):
    url = f"https://www.reddit.com/r/{sub}/new.rss?limit=25"
    resp = requests.get(url, headers=HEADERS, timeout=15)

    if resp.status_code != 200:
        print(f"[r/{sub}] 访问失败，状态码: {resp.status_code}")
        return 0

    root = ET.fromstring(resp.content)
    ns = {"atom": "http://www.w3.org/2005/Atom"}
    entries = root.findall("atom:entry", ns)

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
        print(f"  🔥 [命中] {title} -> {zh_title}")

        msg = (
            f"🪦 发现现成付费需求（r/{sub}）\n\n"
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

    print(f"[r/{sub}] 扫描成功 | 拉取 {len(entries)} 帖 | 最近 {LOOKBACK_MINUTES} 分钟命中 {hit_count} 条")
    return hit_count

if __name__ == "__main__":
    total_hits = 0
    for sub in SUBREDDITS:
        try:
            total_hits += scan_subreddit(sub)
        except Exception as e:
            print(f"[r/{sub}] 扫描异常: {e}")
        time.sleep(1.5)
    print(f"全部扫描完成，本轮共命中 {total_hits} 条高意图需求。")
