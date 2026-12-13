import os
import time
import requests
from web3 import Web3

BOT_TOKEN = os.environ["BOT_TOKEN"]
CHAT_ID = os.environ["CHAT_ID"]

# 净赚阈值（美元）：探矿期设低一点（0.5U），方便观察哪些池子没人卷
MIN_NET_PROFIT_USD = 0.50
# 扫描池子上限（控制单次运行在 1-2 分钟内，防止 RPC 限流）
MAX_VAULTS_TO_SCAN = 60

BASE_RPC = "https://mainnet.base.org"
HYPEREVM_RPC = "https://rpc.hyperliquid.xyz/evm"

# 最小化 ABI：只读 strategy 地址和 callReward 赏金
VAULT_ABI = [
    {
        "inputs": [],
        "name": "strategy",
        "outputs": [{"internalType": "address", "name": "", "type": "address"}],
        "stateMutability": "view",
        "type": "function",
    }
]

STRATEGY_ABI = [
    {
        "inputs": [],
        "name": "callReward",
        "outputs": [{"internalType": "uint256", "name": "", "type": "uint256"}],
        "stateMutability": "view",
        "type": "function",
    }
]

# HyperEVM 预留策略合约清单（后续挖到新协议直接往这里加地址）
HYPEREVM_STRATEGIES = [
    # {"name": "示例协议", "address": "0x..."}
]


def send_tg(msg):
    try:
        requests.post(
            f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage",
            json={"chat_id": CHAT_ID, "text": msg},
            timeout=10,
        )
    except Exception as e:
        print(f"Telegram 推送失败: {e}")


def get_eth_price():
    try:
        r = requests.get("https://api.beefy.finance/prices", timeout=15)
        if r.status_code == 200:
            data = r.json()
            return float(data.get("ETH") or data.get("WETH") or 3000.0)
    except Exception:
        pass
    return 3000.0


def scan_base_beefy():
    print("=== 开始扫描 Base 链 Beefy 机枪池赏金 ===")
    w3 = Web3(Web3.HTTPProvider(BASE_RPC, request_kwargs={"timeout": 15}))
    if not w3.is_connected():
        print("[Base] RPC 连接失败")
        return 0

    eth_price = get_eth_price()
    gas_price_wei = w3.eth.gas_price
    # 一次 harvest 交易大约消耗 400,000 Gas
    est_gas_eth = (gas_price_wei * 400_000) / 1e18
    est_gas_usd = est_gas_eth * eth_price
    print(f"[Base] 连接成功 | ETH=${eth_price:.2f} | 预估单次 Harvest Gas=${est_gas_usd:.4f}")

    try:
        resp = requests.get("https://api.beefy.finance/vaults", timeout=20)
        all_vaults = resp.json()
    except Exception as e:
        print(f"[Base] 拉取 Beefy 池子列表失败: {e}")
        return 0

    base_vaults = [
        v for v in all_vaults
        if v.get("chain") == "base" and v.get("status") == "active" and v.get("earnContractAddress")
    ]
    print(f"[Base] 共找到 {len(base_vaults)} 个活跃池子，本次扫描前 {min(len(base_vaults), MAX_VAULTS_TO_SCAN)} 个...")

    hits = 0
    checked = 0
    for v in base_vaults[:MAX_VAULTS_TO_SCAN]:
        vault_name = v.get("name", v.get("id", "Unknown"))
        vault_addr = v.get("earnContractAddress")
        strat_addr = v.get("strategy")

        try:
            if not strat_addr:
                vault_contract = w3.eth.contract(
                    address=Web3.to_checksum_address(vault_addr), abi=VAULT_ABI
                )
                strat_addr = vault_contract.functions.strategy().call()

            strat_contract = w3.eth.contract(
                address=Web3.to_checksum_address(strat_addr), abi=STRATEGY_ABI
            )
            reward_wei = strat_contract.functions.callReward().call()
            checked += 1

            if reward_wei > 0:
                reward_eth = reward_wei / 1e18
                reward_usd = reward_eth * eth_price
                net_profit_usd = reward_usd - est_gas_usd

                if net_profit_usd >= MIN_NET_PROFIT_USD:
                    hits += 1
                    print(f"  💰 [命中] {vault_name} | 赏金=${reward_usd:.2f} | 净赚=${net_profit_usd:.2f}")
                    msg = (
                        f"🧹 【Base 链清道夫探矿命中】\n"
                        f"📦 池子：{vault_name}\n"
                        f"💰 当前可领赏金：${reward_usd:.2f} ({reward_eth:.6f} ETH)\n"
                        f"⛽ 预估 Gas 费：${est_gas_usd:.4f}\n"
                        f"📈 预计净赚：${net_profit_usd:.2f}\n\n"
                        f"🔗 策略合约（查 BaseScan）：\n"
                        f"https://basescan.org/address/{strat_addr}#writeContract"
                    )
                    send_tg(msg)
                    time.sleep(0.5)
        except Exception:
            # 部分特殊池子没有 callReward 接口，直接跳过
            continue

        time.sleep(0.15)

    print(f"[Base] 扫描完成 | 有效读取 {checked} 个策略合约 | 命中 {hits} 个高赏金池")
    return hits


def check_hyperevm():
    print("\n=== 检查 HyperEVM (Chain ID 999) 通道状态 ===")
    try:
        w3 = Web3(Web3.HTTPProvider(HYPEREVM_RPC, request_kwargs={"timeout": 15}))
        if w3.is_connected():
            block = w3.eth.block_number
            gas_gwei = w3.from_wei(w3.eth.gas_price, "gwei")
            print(f"[HyperEVM] 通道打通 ✅ | 最新区块: {block} | Gas: {gas_gwei:.4f} Gwei")
            print(f"[HyperEVM] 当前监控合约数: {len(HYPEREVM_STRATEGIES)}（待填入新协议地址）")
        else:
            print("[HyperEVM] RPC 连接失败")
    except Exception as e:
        print(f"[HyperEVM] 检查异常: {e}")


if __name__ == "__main__":
    base_hits = scan_base_beefy()
    check_hyperevm()
    print(f"\n四号机本轮探矿结束，共命中 {base_hits} 个待收割目标。")
