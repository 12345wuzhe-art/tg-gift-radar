import os
import re
import requests

BOT_TOKEN = os.environ["BOT_TOKEN"]
CHAT_ID = os.environ["CHAT_ID"]

# 预算上限（15 TON ≈ 47 U）& 最小套利空间（12%）
MAX_PRICE_TON = 15.0
MIN_DISCOUNT = 0.12

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/128.0.0.0 Safari/537.36",
    "Accept-Language": "en-US,en;q=0.9",
}

# 6 个地板价在 6-15 TON 区间、成交最活跃的官方礼物合集
COLLECTIONS = {
    "Light Swords": "lightsword",
    "Santa Hats": "santahat",
    "Sakura Flowers": "sakuraflower",
    "Lol Pops": "lolpop",
    "Stellar Rockets": "stellarrocket",
    "Ice Creams": "icecream",
}

def check_fragment(name, slug):
    url = f"https://fragment.com/gifts/{slug}?sort=price_asc&filter=sale"
    resp = requests.get(url, headers=HEADERS, timeout=15)

    if resp.status_code != 200:
        print(f"[{name}] 访问失败，状态码: {resp.status_code}")
        return

    html = resp.text
    # 提取当前在售的礼物链接与对应的 TON 价格
    links = re.findall(r'href="(/gift/[a-zA-Z0-9_-]+)"', html)
    prices_raw = re.findall(r'icon-ton[^>]*>\s*([0-9][0-9,.]*)\s*<', html)

    # 去重链接并配对价格
    seen = set()
    unique_links = []
    for l in links:
        if l not in seen:
            seen.add(l)
            unique_links.append(l)

    priced = []
    for link, p_str in zip(unique_links, prices_raw):
        try:
            price = float(p_str.replace(",", ""))
            priced.append({"link": f"https://fragment.com{link}", "price": price})
        except ValueError:
            continue

    if len(priced) < 4:
        print(f"[{name}] 抓到有效挂单不足 4 个（当前 {len(priced)} 个）")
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
            json={"chat_id": CHAT_ID, "text": msg},
            timeout=10,
        )

if __name__ == "__main__":
    for name, slug in COLLECTIONS.items():
        try:
            check_fragment(name, slug)
        except Exception as e:
            print(f"[{name}] 扫描异常: {e}")
