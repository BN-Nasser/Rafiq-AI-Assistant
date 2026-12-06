import os
import httpx
import logging

logger = logging.getLogger(__name__)

async def send_message(chat_id, text, file_path=None):
    """Sends a message to a Telegram chat. Returns True on success, False on failure."""
    token = os.getenv("TELEGRAM_BOT_TOKEN")
    if not token: return False
    base_url = f"https://api.telegram.org/bot{token}"
    try:
        async with httpx.AsyncClient(timeout=30) as client:
            await client.post(f"{base_url}/sendMessage", json={
                "chat_id": chat_id,
                "text": text,
                "parse_mode": "Markdown"
            })
            if file_path and os.path.exists(file_path):
                with open(file_path, "rb") as f:
                    await client.post(f"{base_url}/sendDocument", data={"chat_id": chat_id}, files={"document": f})
        return True
    except Exception as e:
        logger.error(f"Telegram send_message failed for chat {chat_id}: {e}")
        return False

async def send_voice(chat_id, audio_path, caption=None):
    """Sends a voice note to a Telegram chat. Returns True on success, False on failure."""
    token = os.getenv("TELEGRAM_BOT_TOKEN")
    if not token: return False
    base_url = f"https://api.telegram.org/bot{token}"
    try:
        async with httpx.AsyncClient(timeout=30) as client:
            with open(audio_path, "rb") as f:
                await client.post(f"{base_url}/sendVoice", data={"chat_id": chat_id, "caption": caption}, files={"voice": f})
        return True
    except Exception as e:
        logger.error(f"Telegram send_voice failed for chat {chat_id}: {e}")
        return False

async def download_file(file_id, dest_path):
    """Downloads a file from Telegram by its file_id. Returns True on success, False on failure."""
    token = os.getenv("TELEGRAM_BOT_TOKEN")
    if not token: return False
    base_url = f"https://api.telegram.org/bot{token}"

    try:
        async with httpx.AsyncClient(timeout=30) as client:
            # Get file path
            res = await client.get(f"{base_url}/getFile", params={"file_id": file_id})
            file_data = res.json()
            if not file_data.get("ok"): return False

            file_path = file_data["result"]["file_path"]
            download_url = f"https://api.telegram.org/file/bot{token}/{file_path}"

            # Download
            res = await client.get(download_url)
            with open(dest_path, "wb") as f:
                f.write(res.content)
        return True
    except Exception as e:
        logger.error(f"Telegram download_file failed for {file_id}: {e}")
        return False
