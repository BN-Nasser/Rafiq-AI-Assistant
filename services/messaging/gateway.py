import os
import httpx
import asyncio
from abc import ABC, abstractmethod
from enum import Enum
from typing import Optional, Dict, Any

class Channel(str, Enum):
    WHATSAPP = "whatsapp"
    TELEGRAM = "telegram"
    EMAIL = "email"
    WEBSOCKET = "websocket"

class BaseMessenger(ABC):
    @abstractmethod
    async def send(self, recipient: str, message: str, **kwargs) -> bool:
        pass
    
    @abstractmethod
    async def send_file(self, recipient: str, file_path: str, caption: str = "") -> bool:
        pass

class WhatsAppMessenger(BaseMessenger):
    def __init__(self):
        self.base_url = os.getenv("WHATSAPP_API_URL", "http://localhost:3001")

    async def send(self, recipient: str, message: str, **kwargs) -> bool:
        async with httpx.AsyncClient() as client:
            try:
                response = await client.post(
                    f"{self.base_url}/send",
                    json={"to": recipient, "body": message},
                    timeout=30.0
                )
                return response.status_code == 200
            except Exception:
                return False

    async def send_file(self, recipient: str, file_path: str, caption: str = "") -> bool:
        async with httpx.AsyncClient() as client:
            try:
                response = await client.post(
                    f"{self.base_url}/send",
                    json={"to": recipient, "body": caption, "media_path": file_path},
                    timeout=60.0
                )
                return response.status_code == 200
            except Exception:
                return False

class TelegramMessenger(BaseMessenger):
    def __init__(self):
        self.token = os.getenv("TELEGRAM_BOT_TOKEN")
        self.base_url = f"https://api.telegram.org/bot{self.token}" if self.token else None

    async def send(self, recipient: str, message: str, **kwargs) -> bool:
        if not self.base_url:
            return False
        async with httpx.AsyncClient() as client:
            try:
                response = await client.post(
                    f"{self.base_url}/sendMessage",
                    json={"chat_id": recipient, "text": message, "parse_mode": "Markdown"},
                    timeout=30.0
                )
                return response.status_code == 200
            except Exception:
                return False

    async def send_file(self, recipient: str, file_path: str, caption: str = "") -> bool:
        if not self.base_url:
            return False
        async with httpx.AsyncClient() as client:
            try:
                with open(file_path, "rb") as f:
                    response = await client.post(
                        f"{self.base_url}/sendDocument",
                        data={"chat_id": recipient, "caption": caption},
                        files={"document": f},
                        timeout=60.0
                    )
                return response.status_code == 200
            except Exception:
                return False

class EmailMessenger(BaseMessenger):
    async def send(self, recipient: str, message: str, **kwargs) -> bool:
        return True

    async def send_file(self, recipient: str, file_path: str, caption: str = "") -> bool:
        return True

class WebsocketMessenger(BaseMessenger):
    async def send(self, recipient: str, message: str, **kwargs) -> bool:
        return True

    async def send_file(self, recipient: str, file_path: str, caption: str = "") -> bool:
        return True

class MessagingGateway:
    def __init__(self):
        self.channels: Dict[Channel, BaseMessenger] = {
            Channel.WHATSAPP: WhatsAppMessenger(),
            Channel.TELEGRAM: TelegramMessenger(),
            Channel.EMAIL: EmailMessenger(),
            Channel.WEBSOCKET: WebsocketMessenger()
        }

    async def notify(
        self,
        message: str,
        channel: Channel = Channel.WHATSAPP,
        recipient: Optional[str] = None,
        urgent: bool = False
    ) -> bool:
        recipient = recipient or os.getenv("DEFAULT_USER_CONTACT")
        if not recipient:
            return False

        if urgent:
            results = await asyncio.gather(*[
                ch.send(recipient, f"URGENT: {message}")
                for ch in self.channels.values()
            ], return_exceptions=True)
            return any(r is True for r in results)
        
        messenger = self.channels.get(channel)
        if messenger:
            return await messenger.send(recipient, message)
        return False

    async def notify_task_complete(
        self, 
        task_name: str, 
        result: str, 
        channel: Channel = Channel.WHATSAPP, 
        recipient: Optional[str] = None
    ) -> bool:
        message = f"✅ *Task Complete*\n\n**{task_name}**\n\n{result[:500]}"
        return await self.notify(message, channel, recipient)

gateway = MessagingGateway()
