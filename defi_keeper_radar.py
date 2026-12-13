import os
import time
import requests
from web3 import Web3

BOT_TOKEN = os.environ["BOT_TOKEN"]
CHAT_ID = os.environ["CHAT_ID"]

# 专盯 400U 本金吃得下的小额坏账区间（美元）
MIN_DEBT_USD = 50.0
MAX_DEBT_USD = 400.0
# 濒危预警线：健康度低于 1.03 就纳入视野，低于 1.00 为可直接清算
WARN_HF_THRESHOLD = 1.03

MORPHO_API = "https://blue-api.morpho.org/graphql"
HYPEREVM_RPC = "https://rpc.hyperliquid.xyz/evm"


def send_tg(msg):
    try:
        requests.post(
            f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage",
            json={"chat_id": CHAT_ID, "text": msg},
            timeout=10,
        )
    except Exception as e:
        print(f"Telegram 推送失败: {e}")


def scan_base_morpho_liquidations():
    print(f"=== 开始扫描 Base 链 Morpho 小额清算 (${MIN_DEBT_USD:.0f}-${MAX_DEBT_USD:.0f}) ===")

    query = """
    query ($minDebt: Float!, $maxDebt: Float!, $maxHf: Float!) {
      marketPositions(
        first: 100
        where: {
          chainId_in: [8453]
          borrowAssetsUsd_gte: $minDebt
          borrowAssetsUsd_lte: $maxDebt
          healthFactor_lte: $maxHf
        }
      ) {
        items {
          healthFactor
          borrowAssetsUsd
          collateralAssetsUsd
          user {
            address
          }
          market {
            uniqueKey
            lltv
            loanAsset {
              symbol
            }
            collateralAsset {
              symbol
            }
          }
        }
      }
    }
    """

    variables = {
        "minDebt": MIN_DEBT_USD,
        "maxDebt": MAX_DEBT_USD,
        "maxHf": WARN_HF_THRESHOLD,
    }

    try:
        resp = requests.post(
            MORPHO_API,
            json={"query": query, "variables": variables},
            headers={"Content-Type": "application/json"},
            timeout=20,
        )
        data = resp.json()
    except Exception as e:
        print(f"[Morpho] 接口请求失败: {e}")
        return 0

    if "errors" in data:
        print(f"[Morpho] GraphQL 查询报错: {data['errors']}")
        return 0

    items = data.get("data", {}).get("marketPositions", {}).get("items", [])
    print(f"[Morpho] Base 链共扫到 {len(items)} 个濒危/可清算小额仓位 (HF <= {WARN_HF_THRESHOLD})")

    # 按健康度从低到高排序（最危险的排最前）
    items = [i for i in items if i.get("healthFactor") is not None]
    items.sort(key=lambda x: float(x["healthFactor"]))

    liquidatable_count = 0
    endangered_count = 0

    for pos in items:
        hf = float(pos["healthFactor"])
        debt_usd = float(pos.get("borrowAssetsUsd") or 0)
        coll_usd = float(pos.get("collateralAssetsUsd") or 0)
        user_addr = pos["user"]["address"]
        market = pos["market"]
        loan_sym = market["loanAsset"]["symbol"] if market.get("loanAsset") else "?"
        coll_sym = market["collateralAsset"]["symbol"] if market.get("collateralAsset") else "?"
        market_key = market["uniqueKey"]

        # 估算清算奖励（Morpho 通常 3%~5% 起步）
        est_bonus_usd = debt_usd * 0.04

        if hf < 1.0:
            liquidatable_count += 1
            print(
                f"  🔥 [可立刻清算!] HF={hf:.4f} | 债务=${debt_usd:.2f} {loan_sym} | "
                f"抵押=${coll_usd:.2f} {coll_sym} | 预估赏金~${est_bonus_usd:.2f} | 用户={user_addr}"
            )
            msg = (
                f"🔥 【Base 链 Morpho 发现可清算小额坏账！】\n"
                f"❤️ 健康度 (HF)：{hf:.4f} (< 1.0)\n"
                f"💸 债务金额：${debt_usd:.2f} ({loan_sym})\n"
                f"🏦 抵押资产：${coll_usd:.2f} ({coll_sym})\n"
                f"💰 预估清算赏金：~${est_bonus_usd:.2f}\n"
                f"👤 借款人：{user_addr}\n\n"
                f"🔗 市场直达：\n"
                f"https://app.morpho.org/market?id={market_key}&network=base"
            )
            send_tg(msg)
            time.sleep(0.5)
        else:
            endangered_count += 1
            if endangered_count <= 10:
                print(
                    f"  ⚠️ [濒危盯防] HF={hf:.4f} | 债务=${debt_usd:.2f} {loan_sym} | "
                    f"抵押=${coll_usd:.2f} {coll_sym} | 用户={user_addr[:10]}..."
                )

    print(
        f"[Morpho] 扫描完成 | 🔥 可立刻清算: {liquidatable_count} 个 | "
        f"⚠️ 濒危盯防 (1.00~{WARN_HF_THRESHOLD}): {endangered_count} 个"
    )
    return liquidatable_count


def check_hyperevm():
    print("\n=== 检查 HyperEVM (Chain ID 999) 通道状态 ===")
    try:
        w3 = Web3(Web3.HTTPProvider(HYPEREVM_RPC, request_kwargs={"timeout": 15}))
        if w3.is_connected():
            block = w3.eth.block_number
            gas_gwei = w3.from_wei(w3.eth.gas_price, "gwei")
            print(f"[HyperEVM] 通道打通 ✅ | 最新区块: {block} | Gas: {gas_gwei:.4f} Gwei")
        else:
            print("[HyperEVM] RPC 连接失败")
    except Exception as e:
        print(f"[HyperEVM] 检查异常: {e}")


if __name__ == "__main__":
    hits = scan_base_morpho_liquidations()
    check_hyperevm()
    print(f"\n四号机本轮探矿结束，发现 {hits} 个可立刻清算的真目标。")
