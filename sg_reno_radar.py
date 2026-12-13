import os
import re
import time
import urllib.parse
import xml.etree.ElementTree as ET
from datetime import datetime, timezone, timedelta
from email.utils import parsedate_to_datetime
import requests

BOT_TOKEN = os.environ["BOT_TOKEN"]
CHAT_ID = os.environ["CHAT_ID"]

# 每次扫最近 45 分钟的新帖与新评论（配合每 30 分钟跑一次）
LOOKBACK_MINUTES = 45

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/128.0.0.0 Safari/537.36",
    "Accept": "application/json, application/rss+xml, application/xml, text/xml;q=0.9, */*;q=0.8",
}

SUBREDDITS = [
    "askSingapore",
    "singapore",
    "SingaporeProperty",
]

# HardwareZone 两个目标板块 RSS
HWZ_FORUMS = {
    "HWZ 房产家居": "https://forums.hardwarezone.com.sg/forums/homeseekers-and-homemakers.74/index.rss",
    "HWZ 设计艺术": "https://forums.hardwarezone.com.sg/forums/design-visual-art-gallery-sig.123/index.rss",
}

CATEGORIES = {
    "🎨 艺术漆": [
        "limewash", "textured paint", "microcement", "venetian plaster",
        "nippon momenti", "feature wall paint", "artistic paint", "lime wash"
    ],
    "🖌️ 油漆/退租补墙": [
        "repaint", "painter", "painting service", "patch wall", "peeling paint",
        "mould wall", "mold wall", "reinstatement", "wall crack", "paint house",
        "paint room", "paint hdb", "paint condo", "painting"
    ],
    "🧱 瓷砖修复": [
        "popped tile", "popping tile", "hollow tile", "cracked tile", "loose tile",
        "tile repair", "regrout", "grouting", "replace tile", "broken tile", "tiles popped"
    ],
    "🚪 柜子修补/安装": [
        "cabinet hinge", "cabinet door", "wardrobe repair", "sliding door track",
        "kitchen cabinet", "install cabinet", "cabinet repair", "wardrobe door",
        "drawer track", "cabinetry"
    ],
    "🪑 家具修复": [
        "furniture repair", "wood scratch", "table repair", "chair repair",
        "varnish", "touch up wood", "restore wood", "wood polish", "sofa repair"
    ],
    "📐 全屋定制/木工": [
        "carpentry", "direct carpenter", "custom wardrobe", "built-in",
        "tatami", "tv console", "study table", "custom cabinet", "bespoke furniture"
    ],
    "🏗️ 综合装修": [
        "direct contractor", "hdb reno", "bto reno", "resale reno",
        "hacking", "renovation contractor", "reno contractor", "reno quote", "handyman"
    ],
}

REPLY_TEMPLATES = {
    "🎨 艺术漆": "Hi! Saw your post about textured/limewash paint. We do direct artistic paint & feature walls in SG (no ID markup). Feel free to DM me your wall size/photo for a quick quote!",
    "🖌️ 油漆/退租补墙": "Hi! Saw you're looking for painting/wall touch-up in SG. We provide direct painting & reinstatement work with neat finishing. Feel free to DM me a photo for a fast estimate!",
    "🧱 瓷砖修复": "Hi! Saw your post about tile repair. We do direct tile replacement & regrouting in SG (no ID markup). Send me a quick photo of the area and I can give you an estimate.",
    "🚪 柜子修补/安装": "Hi! Saw you need help with cabinet/wardrobe repair or installation. We are direct carpenters/contractors in SG. Feel free to DM a photo of the issue for a quick quote!",
    "🪑 家具修复": "Hi! Saw your post about furniture/wood repair. We handle solid wood & furniture touch-up/repair in SG. Feel free to DM me a photo and I'll let you know how we can fix it.",
    "📐 全屋定制/木工": "Hi! Saw you're looking for custom carpentry in SG. We do direct carpentry & custom cabinets (no ID middleman markup). Feel free to DM your measurements/ideas for a quote!",
    "🏗️ 综合装修": "Hi! Saw you're looking for a direct contractor/handyman in SG. We handle direct renovation, painting & carpentry works without ID markup. Feel free to DM your scope/photo for a quick estimate!",
}

POST_INTENT_WORDS = [
    "looking for", "recommend", "quote", "contractor", "handyman",
    "anyone know", "cost", "price", "fix", "repair", "lobang",
    "contact", "how much", "need help", "who to call", "service",
    "any good", "pls intro", "please intro", "pm"
]

COMMENT_INTENT_WORDS = [
    "pm", "dm", "interested", "share contact", "can intro",
    "how much", "same issue", "looking for", "recommend",
    "quote", "contractor", "lobang", "contact", "can share"
]

BLACKLIST = [
    "noisy", "drilling", "complaint", "neighbour", "neighbor",
    "diy", "colour code", "color code", "hdb report", "police"
]

def clean_html(raw_html):
    text = re.sub(r"<[^>]+>", " ", raw_html or "")
    return re.sub(r"\s+", " ", text).strip()

def translate_to_zh(text):
    try:
        url = (
            "https://translate.googleapis.com/translate_a/single"
            f"?client=gtx&sl=en&tl=zh-CN&dt=t&q={urllib.parse.quote(text[:350])}"
        )
        r = requests.get(url, timeout=8)
        if r.status_code == 200:
            parts = r.json()[0]
            return "".join(p[0] for p in parts if p[0])
    except Exception:
        pass
    return "（自动翻译暂不可用，请看原文）"

def fetch_with_retry(url, retries=3, timeout=25):
    for attempt in range(retries):
        try:
            resp = requests.get(url, headers=HEADERS, timeout=timeout)
            if resp.status_code in (422, 429, 502, 503) and attempt < retries - 1:
                time.sleep(6)
                continue
            return resp
        except requests.exceptions.Timeout:
            if attempt < retries - 1:
                time.sleep(5)
            else:
                raise
    return resp

def match_lead(text, intent_words):
    t = text.lower()
    if any(b in t for b in BLACKLIST):
        return [], []
    matched_cats = []
    for cat, kws in CATEGORIES.items():
        if any(kw in t for kw in kws):
            matched_cats.append(cat)
    if not matched_cats:
        return [], []
    matched_intents = [iw for iw in intent_words if iw in t]
    if not matched_intents:
        return [], []
    return matched_cats, matched_intents

def send_tg(source_name, lead_type, cats, raw_text, link):
    primary_cat = cats[0]
    cat_str = " / ".join(cats)
    snippet = raw_text.strip().replace("\n", " ")[:260]
    zh_text = translate_to_zh(snippet)
    reply_tpl = REPLY_TEMPLATES.get(primary_cat, "")

    print(f"  🎯 [命中-{source_name}] {cat_str} | {snippet[:60]}")
    msg = (
        f"🎯 【{cat_str}】新线索（{lead_type}）\n"
        f"📍 来源：{source_name}\n\n"
        f"🇨🇳 客户要什么：\n{zh_text}\n\n"
        f"🇬🇧 原文：\n{snippet}\n\n"
        f"💬 现成英文回复（长按复制）：\n{reply_tpl}\n\n"
        f"👉 1秒直达截单：\n{link}"
    )
    requests.post(
        f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage",
        json={"chat_id": CHAT_ID, "text": msg},
        timeout=10,
    )

def scan_reddit(cutoff_ts):
    total_hits = 0
    for sub in SUBREDDITS:
        # 1. 扫新发求助帖
        sub_url = f"https://arctic-shift.photon-reddit.com/api/posts/search?subreddit={sub}&limit=25&sort=desc"
        try:
            resp = fetch_with_retry(sub_url)
            if resp.status_code == 200:
                posts = resp.json().get("data", [])
                hits = 0
                for p in posts:
                    if p.get("created_utc", 0) < cutoff_ts:
                        continue
                    title = p.get("title") or ""
                    body = p.get("selftext") or ""
                    full_text = f"{title} {body}".strip()
                    cats, _ = match_lead(full_text, POST_INTENT_WORDS)
                    if cats:
                        permalink = p.get("permalink", "")
                        link = f"https://www.reddit.com{permalink}" if permalink else p.get("url", "")
                        send_tg(f"Reddit r/{sub}", "屋主发帖求助", cats, full_text, link)
                        hits += 1
                        total_hits += 1
                        time.sleep(0.5)
                print(f"[r/{sub} 发帖] 扫描成功 | 拉取 {len(posts)} 帖 | 命中 {hits} 条")
            else:
                print(f"[r/{sub} 发帖] 访问失败，状态码: {resp.status_code}")
        except Exception as e:
            print(f"[r/{sub} 发帖] 扫描异常: {e}")

        time.sleep(4.0)

        # 2. 扫评论区截胡
        com_url = f"https://arctic-shift.photon-reddit.com/api/comments/search?subreddit={sub}&limit=50&sort=desc"
        try:
            resp = fetch_with_retry(com_url)
            if resp.status_code == 200:
                comments = resp.json().get("data", [])
                hits = 0
                for c in comments:
                    if c.get("created_utc", 0) < cutoff_ts:
                        continue
                    body = c.get("body") or ""
                    cats, _ = match_lead(body, COMMENT_INTENT_WORDS)
                    if cats:
                        permalink = c.get("permalink", "")
                        if permalink:
                            link = f"https://www.reddit.com{permalink}"
                        else:
                            link_id = (c.get("link_id") or "").replace("t3_", "")
                            cid = c.get("id") or ""
                            link = f"https://www.reddit.com/r/{sub}/comments/{link_id}/_/{cid}/"
                        send_tg(f"Reddit r/{sub}", "评论区截胡", cats, body, link)
                        hits += 1
                        total_hits += 1
                        time.sleep(0.5)
                print(f"[r/{sub} 评论] 扫描成功 | 拉取 {len(comments)} 条 | 命中 {hits} 条")
            else:
                print(f"[r/{sub} 评论] 访问失败，状态码: {resp.status_code}")
        except Exception as e:
            print(f"[r/{sub} 评论] 扫描异常: {e}")

        time.sleep(4.0)
    return total_hits

def scan_hwz(cutoff_ts):
    total_hits = 0
    for forum_name, rss_url in HWZ_FORUMS.items():
        hits = 0
        try:
            resp = fetch_with_retry(rss_url)
            if resp.status_code == 200:
                root = ET.fromstring(resp.content)
                items = root.findall(".//item")
                for item in items:
                    pub_date_str = item.findtext("pubDate") or ""
                    if pub_date_str:
                        try:
                            pub_ts = parsedate_to_datetime(pub_date_str).timestamp()
                            if pub_ts < cutoff_ts:
                                continue
                        except Exception:
                            pass

                    title = item.findtext("title") or ""
                    desc = clean_html(item.findtext("description") or "")
                    link = item.findtext("link") or ""
                    full_text = f"{title} {desc}".strip()

                    cats, _ = match_lead(full_text, POST_INTENT_WORDS)
                    if cats:
                        send_tg(forum_name, "本地屋主发帖", cats, full_text, link)
                        hits += 1
                        total_hits += 1
                        time.sleep(0.5)
                print(f"[{forum_name}] 扫描成功 | 拉取 {len(items)} 帖 | 命中 {hits} 条")
            else:
                print(f"[{forum_name}] 访问失败，状态码: {resp.status_code}")
        except Exception as e:
            print(f"[{forum_name}] 扫描异常: {e}")

        time.sleep(2.0)
    return total_hits

if __name__ == "__main__":
    cutoff_ts = (datetime.now(timezone.utc) - timedelta(minutes=LOOKBACK_MINUTES)).timestamp()
    reddit_hits = scan_reddit(cutoff_ts)
    hwz_hits = scan_hwz(cutoff_ts)
    print(f"全部扫描完成，本轮共命中 {reddit_hits + hwz_hits} 条新加坡装修/维修精准线索。")
