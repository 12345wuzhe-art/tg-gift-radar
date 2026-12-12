import os
import requests

BOT_TOKEN = os.environ["BOT_TOKEN"]
CHAT_ID = os.environ["CHAT_ID"]

# 预算上限（15 TON ≈ 47 U）& 最小套利空间（12%）
MAX_PRICE_TON = 15.0
MIN_DISCOUNT = 0.12

API_URL = "https://api.getgems.io/graphql"

# 伪装成正常浏览器访问，绕过基础反爬拦截
HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/128.0.0.0 Safari/537.36",
    "Content-Type": "application/json",
    "Accept": "application/json",
    "Origin": "https://getgems.io",
    "Referer": "https://getgems.io/",
}

COLLECTIONS = {
    "Jingle Bells": "EQCehrkZtKDtVe0qyvBAsrHx3hW-hroQyDrS_MZOOVYth2DG",
    "Light Swords": "EQDRrfw5pgIC4e6NafUAx52Z9Ym6q1k26xxaXR_qx0LKJJ7D",
    "Love Potions": "EQD7yDu2WCgd9Uzx1dF_DQkWK7IZJJ4Mp9M9g1rGUUiQE43m",
    "Bonded Rings": "EQCMBgeRNOjZo6A_GpF4G66VTA8V4vpSitIZzJP3Qz4ZO5YM",
    "Loot Bags": "EQCE80Aln8YfldnQLwWMvOfloLGgmPY0eGDJz9ufG3gRui3D",
    "Heart Lockets": "EQC4XEulxb05Le5gF6esMtDWT5XZ6tlzlMBQGNsqffxpdC5U",
}

def check_arbitrage(name, address):
    query = """
    query($addr: String!) {
      nftItemsByCollection(collectionAddress: $addr, first: 6, sort: "price_asc") {
        items {
          name
          address
          sale {
            ... on NftSaleFixPrice {
              fullPrice
            }
          }
        }
      }
    }
    """
    resp = requests.post(
        API_URL,
        headers=HEADERS,
        json={"query": query, "variables": {"addr": address}},
        timeout=15,
    )

    if resp.status_code != 200:
        print(f"[{name}] 接口返回状态码 {resp.status_code}: {resp.text[:100]}")
        return

    data = resp.json()
    items = data.get("data", {}).get("nftItemsByCollection", {}).get("items", [])

    priced = []
    for item in items:
        sale = item.get("sale")
        if sale and sale.get("fullPrice"):
            priced.append({
                "name": item["name"],
                "address": item["address"],
                "price": float(sale["fullPrice"]) / 1e9,
            })

    if len(priced) < 4:
        print(f"[{name}] 有效挂单不足 4 个，跳过")
        return

    cheapest = priced[0]
    market_avg = sum(x["price"] for x in priced[1:4]) / 3.0
    discount = (market_avg - cheapest["price"]) / market_avg

    print(f"[{name}] 扫描成功 | 最低价: {cheapest['price']:.2f} TON | 盘口均价: {market_avg:.2f} TON | 差价: {discount*100:.1f}%")

    if cheapest["price"] <= MAX_PRICE_TON and discount >= MIN_DISCOUNT:
        buy_link = f"https://getgems.io/nft/{cheapest['address']}"
        est_profit = market_avg * 0.98 - cheapest["price"]
        msg = (
            f"🚨 发现真错价急甩单！\n\n"
            f"📦 合集：{name}\n"
            f"🏷️ 编号：{cheapest['name']}\n"
            f"💰 最低挂单：{cheapest['price']:.2f} TON\n"
            f"📊 盘口均价：{market_avg:.2f} TON（第2-4名）\n"
            f"🔥 低于盘口：{discount*100:.1f}%\n"
            f"💵 扣费预估利润：+{est_profit:.2f} TON\n\n"
            f"👉 1秒直达抢购：\n{buy_link}"
        )
        requests.post(
            f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage",
            json={"chat_id": CHAT_ID, "text": msg},
            timeout=10,
        )

if __name__ == "__main__":
    for name, addr in COLLECTIONS.items():
        try:
            check_arbitrage(name, addr)
        except Exception as e:
            print(f"[{name}] 扫描异常: {e}")
