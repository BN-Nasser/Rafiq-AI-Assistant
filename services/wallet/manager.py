import os
import re
import httpx
from typing import Dict, Any, Optional

_ETH_ADDRESS = re.compile(r"\b0x[0-9a-fA-F]{40}\b")


class AIWallet:
    """
    Read-only Ethereum balance lookup (public data via Etherscan).
    It does not hold keys, sign, simulate or send transactions.
    """
    def __init__(self, network: str = "ethereum"):
        self.network = network

    @property
    def api_key(self) -> Optional[str]:
        # Read at call time so a key added to the environment later is picked up.
        return os.getenv("ETHERSCAN_API_KEY") or None

    @staticmethod
    def extract_address(text: str) -> Optional[str]:
        m = _ETH_ADDRESS.search(text or "")
        return m.group(0) if m else None

    async def get_balance(self, address: str) -> Dict[str, Any]:
        """Fetch balance for a given address."""
        if self.network != "ethereum":
            return {"error": "Network not supported"}
        if not self.api_key:
            return {"error": "ETHERSCAN_API_KEY is not set"}
        params = {"module": "account", "action": "balance", "address": address,
                  "tag": "latest", "apikey": self.api_key}
        try:
            async with httpx.AsyncClient(timeout=15) as client:
                resp = await client.get("https://api.etherscan.io/api", params=params)
                data = resp.json()
        except Exception:
            # Never echo the exception: it can contain the request URL with the key.
            return {"error": "Could not reach the explorer API"}
        if data.get("status") == "1":
            try:
                wei = int(data["result"])
            except (KeyError, TypeError, ValueError):
                return {"error": "Unexpected response from explorer API"}
            return {"balance_wei": data["result"], "balance_eth": wei / 10**18}
        return {"error": "Explorer API returned no balance for this address"}

    async def answer(self, user_input: str) -> str:
        """Reply text for a wallet request. Honest about what is supported."""
        address = self.extract_address(user_input)
        if not address:
            return ("💰 I can look up the public ETH balance of an address. "
                    "Send me an address that starts with 0x. "
                    "I can't hold funds, simulate or send transactions.")
        res = await self.get_balance(address)
        if "error" in res:
            return f"⚠️ Couldn't read that balance: {res['error']}."
        return f"💰 Balance of {address[:6]}...{address[-4:]}: {res['balance_eth']:.6f} ETH"


wallet_manager = AIWallet()
