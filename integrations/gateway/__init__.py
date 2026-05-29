"""
Rafiq Unified Gateway — Central message routing and session management.
Inspired by OpenClaw's Gateway architecture.
"""
from integrations.gateway.protocol import UnifiedMessage, UnifiedResponse, MediaAttachment
from integrations.gateway.gateway import RafiqGateway

__all__ = ["RafiqGateway", "UnifiedMessage", "UnifiedResponse", "MediaAttachment"]
