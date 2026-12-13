import os
import time
import urllib.parse
from datetime import datetime, timezone, timedelta
import requests

BOT_TOKEN = os.environ["BOT_TOKEN"]
# 推送到总控群的 2号-软件掘墓 话题
GROUP_CHAT_ID = "-1005841435748"
THREAD_ID = 4

# 抓取最近 35 分钟内的新帖（配合每 30 分钟跑一次，防重复）
LOOKBACK_MINUTES = 35

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
}

SUBREDDITS = [
    "software",
    "chrome",
    "productivity",
    "SaaS",
    "shopify",
    "Entrepreneur",
]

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

def send_tg(source, title, matched, link):
    zh_title = translate_to_zh(title)
    print(f"  🔥 [命中] {title} -> {zh_title}")
    msg = (
        f"🪦 发现现成付费需求（{source}）\n\n"
        f"🇨🇳 中文：{zh_title}\n"
        f"🇬🇧 原文：{title}\n"
        f"🎯 命中词：{', '.join(matched)}\n\n"
        f"👉 直达原帖：\n{link}"
    )
    requests.post(
        f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage",
        json={
            "chat_id": GROUP_CHAT_ID,
            "message_thread_id": THREAD_ID,
            "text": msg,
        },
        timeout=10,
    )

def fetch_with_retry(url, retries=2, timeout=30):
    for attempt in range(retries):
        try:
            return requests.get(url, headers=HEADERS, timeout=timeout)
        except requests.exceptions.Timeout:
            if attempt < retries - 1:
                time.sleep(2)
            else:
                raise

def scan_reddit_mirror(cutoff_ts):
    total_hits = 0
    for sub in SUBREDDITS:
        url = f"https://api.pullpush.io/reddit/search/submission/?subreddit={sub}&size=25&sort=desc&sort_type=created_utc"
        try:
            resp = fetch_with_retry(url)
            if resp.status_code != 200:
                print(f"[Reddit r/{sub}] 访问失败，状态码: {resp.status_code}")
                continue

            posts = resp.json().get("data", [])
            hits = 0
            for p in posts:
                created = p.get("created_utc", 0)
                if created < cutoff_ts:
                    continue
                title = (p.get("title") or "").strip()
                title_lower = title.lower()
                matched = [kw for kw in KEYWORDS if kw in title_lower]
                if not matched:
                    continue

                permalink = p.get("permalink", "")
                link = f"https://www.reddit.com{permalink}" if permalink else p.get("full_link", "")
                send_tg(f"Reddit r/{sub}", title, matched, link)
                hits += 1
                total_hits += 1
                time.sleep(0.5)

            print(f"[Reddit r/{sub}] 扫描成功 | 拉取 {len(posts)} 帖 | 命中 {hits} 条")
        except Exception as e:
            print(f"[Reddit r/{sub}] 扫描异常: {e}")
        time.sleep(2.0)
    return total_hits

def scan_hacker_news(cutoff_ts):
    url = f"https://hn.algolia.com/api/v1/search_by_date?tags=story&hitsPerPage=50&numericFilters=created_at_i>{int(cutoff_ts)}"
    hits = 0
    try:
        resp = fetch_with_retry(url, retries=2, timeout=15)
        if resp.status_code != 200:
            print(f"[HackerNews] 访问失败，状态码: {resp.status_code}")
            return 0

        items = resp.json().get("hits", [])
        for item in items:
            title = (item.get("title") or "").strip()
            title_lower = title.lower()
            matched = [kw for kw in KEYWORDS if kw in title_lower]
            if not matched:
                continue

            obj_id = item.get("objectID", "")
            link = f"https://news.ycombinator.com/item?id={obj_id}"
            send_tg("Hacker News", title, matched, link)
            hits += 1
            time.sleep(0.5)

        print(f"[HackerNews] 扫描成功 | 拉取 {len(items)} 帖 | 命中 {hits} 条")
    except Exception as e:
        print(f"[HackerNews] 扫描异常: {e}")
    return hits

if __name__ == "__main__":
    cutoff_ts = (datetime.now(timezone.utc) - timedelta(minutes=LOOKBACK_MINUTES)).timestamp()
    r_hits = scan_reddit_mirror(cutoff_ts)
    h_hits = scan_hacker_news(cutoff_ts)
    print(f"全部扫描完成，本轮共命中 {r_hits + h_hits} 条高意图需求。")
