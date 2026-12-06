import logging
import asyncio
from typing import Dict, Any, List, Optional

# Placeholder classes for individual channels
class BaseChannel:
    async def send_text(self, target_id: str, text: str): pass
    async def send_file(self, target_id: str, file_path: str): pass
    async def send_image(self, target_id: str, image_path: str): pass
    async def send_confirmation(self, target_id: str, message: str): pass
    async def ping(self) -> bool: return True

class TelegramChannel(BaseChannel):
    def __init__(self, config):
        self.token = config.get("channels", {}).get("telegram_token")
    
    async def send_text(self, target_id: str, text: str):
        import aiohttp
        url = f"https://api.telegram.org/bot{self.token}/sendMessage"
        async with aiohttp.ClientSession() as session:
            await session.post(url, json={"chat_id": target_id, "text": text})

    async def send_file(self, target_id: str, file_path: str):
        import aiohttp
        url = f"https://api.telegram.org/bot{self.token}/sendDocument"
        data = aiohttp.FormData()
        data.add_field('chat_id', target_id)
        data.add_field('document', open(file_path, 'rb'))
        async with aiohttp.ClientSession() as session:
            await session.post(url, data=data)

    async def ping(self): return bool(self.token)

class WhatsAppChannel(BaseChannel):
    def __init__(self, config):
        self.base_url = "http://localhost:3001"
    
    async def send_text(self, target_id: str, text: str):
        import aiohttp
        logging.info(f"WhatsApp: Sending text to {target_id}")
        async with aiohttp.ClientSession() as session:
            try:
                async with session.post(f"{self.base_url}/send", json={"to": target_id, "body": text}) as resp:
                    if resp.status != 200:
                        logging.error(f"WhatsApp: Failed to send text. Status: {resp.status}")
            except Exception as e:
                logging.error(f"WhatsApp: Error sending text: {e}")

    async def send_file(self, target_id: str, file_path: str):
        import aiohttp
        logging.info(f"WhatsApp: Sending file {file_path} to {target_id}")
        async with aiohttp.ClientSession() as session:
            try:
                async with session.post(f"{self.base_url}/send", json={
                    "to": target_id, 
                    "body": "Here is your file:", 
                    "media_path": file_path
                }) as resp:
                    if resp.status != 200:
                        logging.error(f"WhatsApp: Failed to send file. Status: {resp.status}")
                    else:
                        logging.info("WhatsApp: File sent successfully.")
            except Exception as e:
                logging.error(f"WhatsApp: Error sending file: {e}")

    async def ping(self):
        import aiohttp
        try:
            async with aiohttp.ClientSession() as session:
                async with session.get(f"{self.base_url}/status") as resp:
                    return resp.status == 200
        except Exception: return False

class EmailChannel(BaseChannel):
    def __init__(self, config): self.config = config
    async def send_text(self, target_id: str, text: str): print(f"[Email] Sending to {target_id}: {text}")
    async def ping(self): return True

class ChannelManager:
    """
    Central manager for all communication channels.
    All Rafiq responses pass through here.
    """
    def __init__(self, config: dict):
        self.config = config
        self.channels: Dict[str, BaseChannel] = {}
        self._init_channels()

    def _init_channels(self):
        ch_cfg = self.config.get("channels", {})
        if ch_cfg.get("telegram"):
            self.channels["telegram"] = TelegramChannel(self.config)
        if ch_cfg.get("whatsapp"):
            self.channels["whatsapp"] = WhatsAppChannel(self.config)
        if ch_cfg.get("email"):
            self.channels["email"] = EmailChannel(self.config)

    async def send_response(self, result: dict, channel: str, sender_id: str):
        """
        Send response to the correct channel.
        Handles text, files, and images automatically.
        """
        if channel not in self.channels:
            logging.error(f"Channel {channel} not enabled")
            return

        ch = self.channels[channel]

        # Text response
        if result.get("chat_reply"):
            await ch.send_text(sender_id, result["chat_reply"])
        elif result.get("text"):
            await ch.send_text(sender_id, result["text"])

        # File response
        file_path = result.get("file_path") or result.get("attachment")
        if file_path:
            await ch.send_file(sender_id, file_path)

        # Image response
        if result.get("image_path"):
            await ch.send_image(sender_id, result["image_path"])

        # Confirmation
        if result.get("requires_confirmation"):
            confirm_msg = result.get("confirmation_message", "Do you want to proceed?")
            await ch.send_confirmation(sender_id, confirm_msg)

    async def broadcast(self, message: str):
        """Send message to all enabled channels."""
        tasks = []
        for ch in self.channels.values():
            tasks.append(ch.send_text("all", message))
        if tasks:
            await asyncio.gather(*tasks)

    def get_active_channels(self) -> List[str]:
        return list(self.channels.keys())

    async def health_check(self) -> Dict[str, bool]:
        """Check status of each channel."""
        results = {}
        for name, ch in self.channels.items():
            results[name] = await ch.ping()
        return results
