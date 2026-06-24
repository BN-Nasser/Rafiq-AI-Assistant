# Jitsi Integration with Rafiq
# يمكن استخدام meet.jit.si مباشرة أو self-hosted

import requests
import json
from datetime import datetime
from typing import Dict, Any

class JitsiIntegration:
    """
    Jitsi Meeting Integration for Rafiq
    - مفتوح المصدر 100%
    - مجاني تماماً
    - WebRTC كامل
    
    Capabilities:
    1. create_room()   — Generate room URL (instant, no API needed)
    2. get_bot()       — Get headless bot to join & record meetings
    3. join_and_record() — One-shot: join → record → analyze → leave
    """
    
    def __init__(self):
        self.base_url = "http://localhost:8000"  # Jitsi Web URL بعد التثبيت
        self.public_url = "https://meet.jit.si"  # أو استخدم meet.jit.si مباشرة
    
    def create_room(self, room_name: str, display_name: str = "Rafiq") -> Dict[str, Any]:
        """
        إنشاء اجتماع Jitsi جديد
        
        Args:
            room_name: اسم الغرفة (يستخدم في الرابط)
            display_name: اسم العرض للمشارك
            
        Returns:
            معلومات الاجتماع (الرابط، المعرف، إلخ)
        """
        # Jitsi لا يحتاج API لإنشاء الغرف
        # فقط انضم للرابط وسيتم إنشاء الغرفة تلقائياً
        
        room_url = f"{self.public_url}/{room_name}"
        
        meeting_info = {
            "room_name": room_name,
            "join_url": room_url,
            "display_name": display_name,
            "created_at": datetime.now().isoformat(),
            "platform": "Jitsi Meet",
            "features": [
                "Screen sharing",
                "Recording",
                "Chat",
                "HD video",
                "Mobile friendly",
                "No registration required"
            ]
        }
        
        return meeting_info
    
    def get_room_url(self, room_name: str) -> str:
        """احصل على رابط الاجتماع"""
        return f"{self.public_url}/{room_name}"
    
    @staticmethod
    def create_random_room():
        """إنشاء غرفة بـ اسم عشوائي"""
        import uuid
        room_name = f"rafiq-{uuid.uuid4().hex[:8]}"
        jitsi = JitsiIntegration()
        return jitsi.create_room(room_name)

    # ── Bot Integration ───────────────────────────────────────────────────────

    @staticmethod
    def get_bot():
        """Get the singleton JitsiBot for joining meetings."""
        from agents.tools.jitsi.bot import get_jitsi_bot
        return get_jitsi_bot()

    @staticmethod
    async def join_and_record(room_url: str, display_name: str = "Rafiq AI 🤖") -> Dict[str, Any]:
        """
        One-shot convenience: create bot → join room → wait for leave command.
        
        Returns bot session info for tracking.
        """
        from agents.tools.jitsi.bot import get_jitsi_bot
        bot = get_jitsi_bot()
        session = await bot.join(room_url, display_name)
        return {
            "session_id": session.session_id,
            "room_url": session.room_url,
            "state": session.state.value,
            "message": f"Rafiq AI bot joined: {room_url}",
        }


# ============ الاستخدام ============

if __name__ == "__main__":
    # إنشاء اجتماع جديد
    jitsi = JitsiIntegration()
    
    # الطريقة 1: إنشاء غرفة محددة
    meeting = jitsi.create_room("rafiq-test-meeting")
    
    print("✅ تم إنشاء اجتماع Jitsi!")
    print(f"\n📊 معلومات الاجتماع:")
    print(f"  الاسم: {meeting['room_name']}")
    print(f"  الرابط: {meeting['join_url']}")
    print(f"  المنصة: {meeting['platform']}")
    print(f"\n🎯 الميزات:")
    for feature in meeting['features']:
        print(f"  ✓ {feature}")
    
    # الطريقة 2: إنشاء غرفة عشوائية
    print("\n" + "="*50)
    random_meeting = JitsiIntegration.create_random_room()
    print(f"\n🎲 اجتماع عشوائي:")
    print(f"  الرابط: {random_meeting['join_url']}")
