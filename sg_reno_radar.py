import os
import time
import urllib.parse
from datetime import datetime, timezone, timedelta
import requests

BOT_TOKEN = os.environ["BOT_TOKEN"]
CHAT_ID = os.environ["CHAT_ID"]

# 每次扫最近 45 分钟的新帖与新评论（配合每 30 分钟跑一次，兼容镜像站微小延迟）
LOOKBACK_MINUTES = 45

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/128.0.0.0 Safari/537.36",
    "Accept": "application/json",
}

SUBREDDITS = [
    "askSingapore",
    "singapore",
    "SingaporeProperty",
]

CATEGORIES = {
    "🎨 艺术漆": [
        "limewash", "textured paint", "microcement", "venetian plaster",
        "nippon momenti", "feature wall paint", "artistic paint", "lime wash"
    ],
    "🖌️ 油漆/退租补墙": [
        "repaint", "painter", "painting service", "patch wall", "peeling paint",
        "mould wall", "mold wall", "reinstatement", "wall crack", "paint house",
        "paint room", "paint hdb", "paint condo"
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
        "hacking", "renovation contractor", "reno contractor", "reno quote"
    ],
}

REPLY_TEMPLATES = {
    "🎨 艺术漆": "Hi! Saw your post/comment about textured/limewash paint. We do direct artistic paint & feature walls in SG (no ID markup). Feel free to DM me your wall size/photo for a quick quote!",
    "🖌️ 油漆/退租补墙": "Hi! Saw you're looking for painting/wall touch-up in SG. We provide direct painting & reinstatement work with neat finishing. Feel free to DM me a photo for a fast estimate!",
    "🧱 瓷砖修复": "Hi! Saw your post/comment about tile repair. We do direct tile replacement & regrouting in SG (no ID markup). Send me a quick photo of the area and I can give you an estimate.",
    "🚪 柜子修补/安装": "Hi! Saw you need help with cabinet/wardrobe repair or installation. We are direct carpenters/contractors in SG. Feel free to DM a photo of the issue for a quick quote!",
    "🪑 家具修复": "Hi! Saw your post about furniture/wood repair. We handle solid wood & furniture touch-up/repair in SG. Feel free to DM me a photo and I'll let you know how we can fix it.",
    "📐 全屋定制/木工": "Hi! Saw you're looking for custom carpentry in SG. We do direct carpentry & custom cabinets (no ID middleman markup). Feel free to DM your measurements/ideas for a quote!",
    "🏗️ 综合装修": "Hi! Saw you're looking for a direct contractor in SG. We handle direct renovation, painting & carpentry works without ID markup. Feel free to DM your floor plan or scope for a quick estimate!",
}

POST_INTENT_WORDS = [
    "looking for", "recommend", "quote", "contractor", "handyman",
    "anyone know", "cost", "price", "fix", "repair", "lobang",
    "contact", "how much", "need help", "who to call", "service"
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

def send_tg(sub, lead_type, cats, raw_text, link):
    primary_cat = cats[0]
    cat_str = " / ".join(cats)
    snippet = raw_text.strip().replace("\n", " ")[:260]
    zh_text = translate_to_zh(snippet)
    reply_tpl = REPLY_TEMPLATES.get(primary_cat, "")

    print(f"  🎯 [命中-{lead_type}] {cat_str} | {snippet[:60]}")
    msg = (
        f"🎯 【{cat_str}】新线索（{lead_type}）\n"
        f"📍 来源：Reddit r/{sub}\n\n"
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

def scan_all(cutoff_ts):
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
                        send_tg(sub, "屋主发帖求助", cats, full_text, link)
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
                        send_tg(sub, "评论区截胡", cats, body, link)
                        hits += 1
                        total_hits += 1
                        time.sleep(0.5)
                print(f"[r/{sub} 评论] 扫描成功 | 拉取 {len(comments)} 条 | 命中 {hits} 条")
            else:
                print(f"[r/{sub} 评论] 访问失败，状态码: {resp.status_code}")
        except Exception as e:
            print(f"[r/{sub} 评论] 扫描异常: {e}")

        time.sleep(4.0)

    print(f"全部扫描完成，本轮共命中 {total_hits} 条新加坡装修/维修精准线索。")

if __name__ == "__main__":
    cutoff_ts = (datetime.now(timezone.utc) - timedelta(minutes=LOOKBACK_MINUTES)).timestamp()
    scan_all(cutoff_ts)
