import os
import time
import urllib.parse
from datetime import datetime, timezone, timedelta
import requests

BOT_TOKEN = os.environ["BOT_TOKEN"]
CHAT_ID = os.environ["CHAT_ID"]

# 每次扫最近 35 分钟的新帖与新评论（配合每 30 分钟跑一次）
LOOKBACK_MINUTES = 35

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
    except
