import os
import re
import time
import urllib.parse
import xml.etree.ElementTree as ET
from datetime import datetime, timezone, timedelta
from email.utils import parsedate_to_datetime
import requests

BOT_TOKEN = os.environ["BOT_TOKEN"]
# 推送到总控群的 3号-新加坡装修客 话题
GROUP_CHAT_ID = "-1005841435748"
THREAD_ID = 6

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
    "any good", "pls intro",
