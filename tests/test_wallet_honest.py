import asyncio

from services.wallet.manager import AIWallet

ADDR = "0x" + "ab" * 20


def test_extract_address():
    w = AIWallet()
    assert w.extract_address(f"balance of {ADDR} please") == ADDR
    assert w.extract_address("no address here") is None


def test_no_address_is_honest_not_connected_claim():
    out = asyncio.run(AIWallet().answer("check my wallet"))
    assert "0x" in out and "connected" not in out.lower()


def test_missing_key_reports_error_without_network(monkeypatch):
    monkeypatch.delenv("ETHERSCAN_API_KEY", raising=False)
    out = asyncio.run(AIWallet().answer(f"balance {ADDR}"))
    assert "ETHERSCAN_API_KEY" in out


def test_balance_formats(monkeypatch):
    w = AIWallet()
    async def fake(addr): return {"balance_wei": "1500000000000000000", "balance_eth": 1.5}
    monkeypatch.setattr(w, "get_balance", fake)
    out = asyncio.run(w.answer(f"balance {ADDR}"))
    assert "1.500000 ETH" in out
