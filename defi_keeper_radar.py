import os
import time
import requests
from web3 import Web3

BOT_TOKEN = os.environ["BOT_TOKEN"]
CHAT_ID = os.environ["CHAT_ID"]

# 净赚阈值（美元）：探矿期保持 0.5U，只推真正能执行通过的真矿
MIN_NET_PROFIT_USD = 0.50
MAX_VAULTS_TO_SCAN = 150

BASE_RPC = "https://mainnet.base.org"
HYPEREVM_RPC = "https://rpc.hyperliquid.xyz/evm"

# Base 链官方 WETH 地址（用于校验赏金是否为真 WETH）
BASE_WETH = "0x4200000000000000000000000000000000000006"
# 模拟散户调用的测试地址（不涉及任何私钥和资金）
DUMMY_CALLER = "0x1111111111111111111111111111111111111111"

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
    },
    {
        "inputs": [],
        "name": "native",
        "outputs": [{"internalType": "address", "name": "", "type": "address"}],
        "stateMutability": "view",
        "type": "function",
    },
    {
        "inputs": [],
        "name": "harvest",
        "outputs": [],
        "stateMutability": "nonpayable",
        "type": "function",
    },
    {
        "inputs": [{"internalType": "address", "name": "callFeeRecipient", "type": "address"}],
        "name": "harvest",
        "outputs": [],
        "stateMutability": "nonpayable",
        "type": "function",
    },
]

HYPEREVM_STRATEGIES = [
    # 后续挖到 HyperEVM 新协议直接往这里加地址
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
            return float(data.get("ETH") or data.get("WETH") or 2000.0)
    except Exception:
        pass
    return 2000.0


def simulate_harvest(strat_contract, caller):
    """
    免费链上模拟执行 harvest，验证散户是否有权限调用。
    返回 (是否通过, 调用方式, 失败原因)
    """
    # 优先尝试带地址参数的 harvest(address)
    try:
        strat_contract.get_function_by_signature("harvest(address)")(caller).call({"from": caller})
        return True, "harvest(address)", ""
    except Exception as e1:
        # 再尝试无参数的 harvest()
        try:
            strat_contract.get_function_by_signature("harvest()")().call({"from": caller})
            return True, "harvest()", ""
        except Exception as e2:
            err = str(e2)[:80]
            return False, "", err


def scan_base_beefy():
    print("=== 开始扫描 Base 链 Beefy 机枪池（带真矿试跑过滤）===")
    w3 = Web3(Web3.HTTPProvider(BASE_RPC, request_kwargs={"timeout": 15}))
    if not w3.is_connected():
        print("[Base] RPC 连接失败")
        return 0

    eth_price = get_eth_price()
    gas_price_wei = w3.eth.gas_price
    est_gas_eth = (gas_price_wei * 450_000) / 1e18
    est_gas_usd = est_gas_eth * eth_price
    print(f"[Base] 连接成功 | ETH=${eth_price:.2f} | 预估单次 Gas=${est_gas_usd:.4f}")

    try:
        resp = requests.get("https://api.beefy.finance/vaults", timeout=20)
        all_vaults = resp.json()
    except Exception as e:
        print(f"[Base] 拉取池子列表失败: {e}")
        return 0

    base_vaults = [
        v for v in all_vaults
        if v.get("chain") == "base" and v.get("status") == "active" and v.get("earnContractAddress")
    ]
    total_to_scan = min(len(base_vaults), MAX_VAULTS_TO_SCAN)
    print(f"[Base] 共 {len(base_vaults)} 个活跃池，本次全量扫描 {total_to_scan} 个...")

    checked = 0
    raw_hits = 0
    blocked_hits = 0
    true_hits = 0

    for v in base_vaults[:total_to_scan]:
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

            if reward_wei <= 0:
                continue

            # 校验赏金币种是否为 WETH
            try:
                native_token = strat_contract.functions.native().call()
                if native_token.lower() != BASE_WETH.lower():
                    continue
            except Exception:
                pass

            reward_eth = reward_wei / 1e18
            reward_usd = reward_eth * eth_price
            net_profit_usd = reward_usd - est_gas_usd

            if net_profit_usd < MIN_NET_PROFIT_USD:
                continue

            raw_hits += 1

            # 核心过滤器：免费链上模拟试跑 harvest
            ok, method_sig, err_msg = simulate_harvest(strat_contract, DUMMY_CALLER)
            if ok:
                true_hits += 1
                print(f"  ✅ [真矿命中!] {vault_name} | 赏金=${reward_usd:.2f} | 净赚=${net_profit_usd:.2f} | 方法={method_sig}")
                msg = (
                    f"✅ 【Base 链真矿命中（试跑通过）】\n"
                    f"📦 池子：{vault_name}\n"
                    f"💰 赏金：${reward_usd:.2f} ({reward_eth:.6f} WETH)\n"
                    f"⛽ 预估 Gas：${est_gas_usd:.4f}\n"
                    f"📈 预计净赚：${net_profit_usd:.2f}\n"
                    f"⚙️ 可调用方法：{method_sig}\n\n"
                    f"🔗 合约直达：\n"
                    f"https://basescan.org/address/{strat_addr}#writeContract"
                )
                send_tg(msg)
                time.sleep(0.5)
            else:
                blocked_hits += 1
                print(f"  ❌ [踢掉假矿] {vault_name} | 表面赏金=${reward_usd:.2f} | 原因: {err_msg}")
        except Exception:
            continue

        time.sleep(0.1)

    print(
        f"[Base] 扫描完成 | 读取 {checked} 个合约 | 表面高赏金 {raw_hits} 个 | "
        f"踢掉权限锁/报错 {blocked_hits} 个 | ✅ 真正可领真矿 {true_hits} 个"
    )
    return true_hits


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
    true_hits = scan_base_beefy()
    check_hyperevm()
    print(f"\n四号机本轮探矿结束，共命中 {true_hits} 个真正可收割的真矿。")
