import os
import requests

BOT_TOKEN = os.environ["BOT_TOKEN"]
CHAT_ID = os.environ["CHAT_ID"]

# 监控参数：最大单笔预算（15 TON 约等于 47 U，可随时调）
MAX_PRICE_TON = 15.0
# 触发报警的最低折扣（0.12 = 低于地板价 12% 以上才报警）
MIN_DISCOUNT = 0.12

API_URL = "https://api.getgems.io/graphql"

# 热门 Telegram 礼物集合地址（稍后把 EQ... 换成你在 Getgems 复制的地址）
COLLECTIONS = {
    "礼物1": "EQC...",
}

def check_floor_and_listings(name, address):
    query = """
    query($addr: String!) {
      nftCollectionByAddress(address: $addr) {
        approximateHoldersCount
        floorPrice
      }
      nftItemsByCollection(collectionAddress: $addr, first: 5, sort: "price_asc") {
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
    resp = requests.post(API_URL, json={"query": query, "variables": {"addr": address}}, timeout=15)
    data = resp.json().get("data", {})
    col = data.get("nftCollectionByAddress")
    items = data.get("nftItemsByCollection", {}).get("items", [])

    if not col or not items or not col.get("floorPrice"):
        return

    floor_ton = float(col["floorPrice"]) / 1e9

    for item in items:
        sale = item.get("sale")
        if not sale or not sale.get("fullPrice"):
            continue
        price_ton = float(sale["fullPrice"]) / 1e9
        if price_ton > MAX_PRICE_TON:
            continue

        discount = (floor_ton - price_ton) / floor_ton
        if discount >= MIN_DISCOUNT:
            buy_link = f"https://getgems.io/nft/{item['address']}"
            msg = (
                f"🚨 发现 TG 礼物错价单！\n\n"
                f"📦 名称：{item['name']}\n"
                f"💰 挂单价：{price_ton:.2f} TON\n"
                f"📊 地板价：{floor_ton:.2f} TON\n"
                f"🔥 低于地板：{discount*100:.1f}%\n\n"
                f"👉 1秒直达抢购：\n{buy_link}"
            )
            requests.post(
                f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage",
                json={"chat_id": CHAT_ID, "text": msg},
                timeout=10,
            )

if __name__ == "__main__":
    for name, addr in COLLECTIONS.items():
        if addr.startswith("EQ"):
            try:
                check_floor_and_listings(name, addr)
            except Exception as e:
                print(f"Error checking {name}: {e}")
