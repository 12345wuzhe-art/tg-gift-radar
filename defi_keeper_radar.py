import os
import time
import requests
from web3 import Web3

BOT_TOKEN = os.environ["BOT_TOKEN"]
# 推送到总控群的 4号-链上清道夫 话题
GROUP_CHAT_ID = "-1005841435748"
THREAD_ID = 8

# 专盯 400U 本金吃得下的小额活矿区间（美元）
MIN_DEBT_USD = 50.0
MAX_DEBT_USD = 400.0
# 核心过滤：踢掉 HF < 0.80 的穿仓死账，只盯 0.80 ~ 1.05 的活矿与濒危猎物
MIN_HF_THRESHOLD = 0.80
WARN_HF_THRESHOLD = 1.05

MORPHO_API = "https://blue-api.morpho.org/graphql"
HYPEREVM_RPC = "https://rpc.hyperliquid.xyz/evm"


def send_tg(msg):
    try:
        requests.post(
            f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage",
            json={
                "chat_id": GROUP_CHAT_ID,
                "message_thread_id": THREAD_ID,
                "text": msg,
            },
            timeout=10,
        )
    except Exception as e:
        print(f"Telegram 推送失败: {e}")


def scan_base_morpho_liquidations():
    print(f"=== 开始扫描 Base 链 Morpho 活矿 (${MIN_DEBT_USD:.0f}-${MAX_DEBT_USD:.0f} | HF {MIN_HF_THRESHOLD}-{WARN_HF_THRESHOLD}) ===")

    query = """
    query ($minHf: Float!, $maxHf: Float!) {
      marketPositions(
        first: 100
        orderBy: HealthFactor
        orderDirection: Asc
        where: {
          chainId_in: [8453]
          borrowShares_gte: 1
          healthFactor_gte: $minHf
          healthFactor_lte: $maxHf
        }
      ) {
        items {
          healthFactor
          state {
            borrowAssetsUsd
            collateralUsd
          }
          user {
            address
          }
          market {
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

    try:
        resp = requests.post(
            MORPHO_API,
            json={"query": query, "variables": {"minHf": MIN_HF_THRESHOLD, "maxHf": WARN_HF_THRESHOLD}},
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
    print(f"[Morpho] Base 链共拉取到 {len(items)} 个非穿仓濒危仓位，开始筛选真活矿...")

    liquidatable_count = 0
    endangered_count = 0
    all_hf_under_1 = 0

    for pos in items:
        hf_raw = pos.get("healthFactor")
        if hf_raw is None:
            continue
        hf = float(hf_raw)
        state = pos.get("state") or {}
        debt_usd = float(state.get("borrowAssetsUsd") or 0)
        coll_usd = float(state.get("collateralUsd") or 0)

        # 铁律：抵押品必须大于债务，否则是穿仓亏钱单，直接跳过
        if coll_usd <= debt_usd:
            continue

        if hf < 1.0:
            all_hf_under_1 += 1

        if debt_usd < MIN_DEBT_USD or debt_usd > MAX_DEBT_USD:
            continue

        user_addr = pos["user"]["address"]
        market = pos.get("market") or {}
        loan_sym = (market.get("loanAsset") or {}).get("symbol", "?")
        coll_sym = (market.get("collateralAsset") or {}).get("symbol", "?")
        est_bonus_usd = min(debt_usd * 0.04, coll_usd - debt_usd)

        if hf < 1.0:
            liquidatable_count += 1
            print(
                f"  🔥 [活矿可清算!] HF={hf:.4f} | 债务=${debt_usd:.2f} {loan_sym} | "
                f"抵押=${coll_usd:.2f} {coll_sym} | 预估净赚~${est_bonus_usd:.2f} | 用户={user_addr}"
            )
            msg = (
                f"🔥 【Base 链 Morpho 发现真·活矿清算！】\n"
                f"❤️ 健康度 (HF)：{hf:.4f} (< 1.0)\n"
                f"💸 债务金额：${debt_usd:.2f} ({loan_sym})\n"
                f"🏦 抵押资产：${coll_usd:.2f} ({coll_sym})\n"
                f"💰 预估清算利润：~${est_bonus_usd:.2f}\n"
                f"👤 借款人：{user_addr}\n\n"
                f"🔗 查借款人地址：\n"
                f"https://basescan.org/address/{user_addr}"
            )
            send_tg(msg)
            time.sleep(0.5)
        else:
            endangered_count += 1
            if endangered_count <= 15:
                print(
                    f"  ⚠️ [濒危盯防] HF={hf:.4f} | 债务=${debt_usd:.2f} {loan_sym} | "
                    f"抵押=${coll_usd:.2f} {coll_sym} | 用户={user_addr[:10]}..."
                )

    print(
        f"[Morpho] 扫描完成 | 全额段非穿仓 HF<1 共 {all_hf_under_1} 个 | "
        f"🔥 $50-$400 活矿可清算: {liquidatable_count} 个 | "
        f"⚠️ $50-$400 濒危盯防: {endangered_count} 个"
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
    print(f"\n四号机本轮探矿结束，发现 {hits} 个真·活矿目标。")
