import os
import re
import time
import requests

BOT_TOKEN = os.environ["BOT_TOKEN"]
# 推送到总控群的 1号-TG礼物 话题
GROUP_CHAT_ID = "-1005841435748"
THREAD_ID = 2

# 预算上限（15 TON ≈ 47 U）& 最小套利空间（10%）
MAX_PRICE_TON = 15.0
MIN_DISCOUNT = 0.10

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/128.0.0.0 Safari/537.36",
    "Accept-Language": "en-US,en;q=0.9",
}

# 20 个高成交量、地板价在 6-15 TON 左右的官方热门合集
COLLECTIONS = {
    "Light Swords": "lightsword",
    "Santa Hats": "santahat",
    "Sakura Flowers": "sakuraflower",
    "Lol Pops": "lolpop",
    "Stellar Rockets": "stellarrocket",
    "Ice Creams": "icecream",
    "Snoop Doggs": "snoopdogg",
    "Myth Masks": "mythmask",
    "Chill Flames": "chillflame",
    "Timeless Books": "timelessbook",
    "Easter Eggs": "easteregg",
    "Liberty Figures": "libertyfigure",
    "Vice Creams": "vicecream",
    "Instant Ramens": "instantramen",
    "Big Years": "bigyear",
    "Victory Medals": "victorymedal",
    "Mood Packs": "moodpack",
    "Swag Bags": "swagbag",
    "Xmas Stockings": "xmasstocking",
    "Candy Canes": "candycane",
}

def check_fragment(name, slug):
    url = f"https://fragment.com/gifts/{slug}?sort=price_asc&filter=sale"
    resp = requests.get(url, headers=HEADERS, timeout=15)

    if resp.status_code != 200:
        print(f"[{name}] 访问失败，状态码: {resp.status_code}")
        return

    html = resp.text
    cards = re.findall(r'<a[^>]+href="(/gift/[^"]+)"[^>]*>(.*?)</a>', html, re.DOTALL)

    priced = []
    seen = set()
    for path, body in cards:
        if path in seen:
            continue
        m = re.search(r'icon-ton[^>]*>\s*([0-9][0-9,\.]*)', body)
        if not m:
            continue
        try:
            price = float(m.group(1).replace(",", ""))
            seen.add(path)
            priced.append({"link": f"https://fragment.com{path}", "price": price})
        except ValueError:
            continue

    if len(priced) < 4:
        print(f"[{name}] 有效挂单不足 4 个（当前 {len(priced)} 个），跳过")
        return

    cheapest = priced[0]
    market_avg = sum(x["price"] for x in priced[1:4]) / 3.0
    discount = (market_avg - cheapest["price"]) / market_avg

    print(f"[{name}] 扫描成功 | 最低价: {cheapest['price']:.2f} TON | 盘口均价: {market_avg:.2f} TON | 差价: {discount*100:.1f}%")

    if cheapest["price"] <= MAX_PRICE_TON and discount >= MIN_DISCOUNT:
        est_profit = market_avg * 0.95 - cheapest["price"]
        msg = (
            f"🚨 发现 Fragment 官方礼物错价单！\n\n"
            f"📦 合集：{name}\n"
            f"💰 最低挂单：{cheapest['price']:.2f} TON\n"
            f"📊 盘口均价：{market_avg:.2f} TON（第2-4名）\n"
            f"🔥 低于盘口：{discount*100:.1f}%\n"
            f"💵 扣费预估利润：+{est_profit:.2f} TON\n\n"
            f"👉 1秒直达抢购：\n{cheapest['link']}"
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

if __name__ == "__main__":
    for name, slug in COLLECTIONS.items():
        try:
            check_fragment(name, slug)
        except Exception as e:
            print(f"[{name}] 扫描异常: {e}")
        time.sleep(0.6)
