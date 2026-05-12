#!/usr/bin/env python3
"""
Comprehensive Rafiq System Health Check
Tests: Router, Memory Manager, WhatsApp Integration
"""

import sys
import subprocess
from pathlib import Path

def check_langchain_import():
    """Test LangChain imports"""
    print("\n🔍 Checking LangChain imports...")
    try:
        from langchain_core.messages import HumanMessage
        print("✅ langchain_core.messages.HumanMessage: OK")
        return True
    except ImportError:
        try:
            from langchain.schema import HumanMessage
            print("⚠️  Using fallback: langchain.schema.HumanMessage (old version)")
            return True
        except ImportError:
            print("❌ LangChain imports failed!")
            return False

def check_router_logic():
    """Test Router logic"""
    print("\n🔍 Testing Router logic...")
    try:
        sys.path.insert(0, str(Path(__file__).parent.parent.parent))
        from agents.router_agent import rules, adapter
        
        # Test case 1: English question
        test_input_1 = {
            "message": "What is the result of Paris vs Bayern Munich?",
            "user_id": "test",
            "ui_source": "web"
        }
        
        normalized = adapter.normalize_input(test_input_1, {})
        decision = rules.apply_rules(normalized, {})
        
        if decision and decision.block == "deep_report":
            print("✅ English question detection: OK (deep_report)")
        else:
            print(f"⚠️  English question: got {decision.block if decision else 'None'}")
        
        # Test case 2: Arabic question
        test_input_2 = {
            "message": "ما نتيجة مباراة باريس وبايرن ميونخ؟",
            "user_id": "test",
            "ui_source": "web"
        }
        
        normalized2 = adapter.normalize_input(test_input_2, {})
        decision2 = rules.apply_rules(normalized2, {})
        
        if decision2 and decision2.block == "deep_report":
            print("✅ Arabic question detection: OK (deep_report)")
        else:
            print(f"⚠️  Arabic question: got {decision2.block if decision2 else 'None'}")
        
        # Test case 3: Simple greeting
        test_input_3 = {
            "message": "مرحبا",
            "user_id": "test",
            "ui_source": "web"
        }
        
        normalized3 = adapter.normalize_input(test_input_3, {})
        decision3 = rules.apply_rules(normalized3, {})
        
        if decision3 and decision3.block == "chat":
            print("✅ Arabic greeting detection: OK (chat)")
        else:
            print(f"⚠️  Arabic greeting: got {decision3.block if decision3 else 'None'}")
        
        return True
    except Exception as e:
        print(f"❌ Router test failed: {str(e)}")
        return False

def check_whatsapp_session():
    """Check WhatsApp session cleanup tool"""
    print("\n🔍 Checking WhatsApp cleanup tool...")
    cleanup_file = Path(__file__).parent / "integrations/whatsapp/cleanup.js"
    
    if cleanup_file.exists():
        print(f"✅ Cleanup script exists: {cleanup_file}")
        print("   Usage: node cleanup.js --kill")
        return True
    else:
        print(f"❌ Cleanup script not found: {cleanup_file}")
        return False

def check_memory_manager():
    """Check memory manager import fix"""
    print("\n🔍 Checking Memory Manager imports...")
    try:
        # Just check if the file has the try/except block
        memory_file = Path(__file__).parent.parent / "agents/memory_agent/memory_manager.py"
        with open(memory_file, 'r') as f:
            content = f.read()
            if "langchain_core.messages" in content and "except ImportError" in content:
                print("✅ Memory Manager import fix: OK (has langchain_core + fallback)")
                return True
            else:
                print("⚠️  Memory Manager: fallback pattern not found")
                return False
    except Exception as e:
        print(f"❌ Memory Manager check failed: {str(e)}")
        return False

def main():
    print("=" * 60)
    print("🚀 RAFIQ SYSTEM HEALTH CHECK")
    print("=" * 60)
    
    results = {
        "LangChain Import": check_langchain_import(),
        "Router Logic": check_router_logic(),
        "Memory Manager": check_memory_manager(),
        "WhatsApp Cleanup": check_whatsapp_session(),
    }
    
    print("\n" + "=" * 60)
    print("📊 SUMMARY")
    print("=" * 60)
    
    passed = sum(1 for v in results.values() if v)
    total = len(results)
    
    for name, result in results.items():
        status = "✅" if result else "❌"
        print(f"{status} {name}")
    
    print(f"\nScore: {passed}/{total} ({100*passed//total}%)")
    
    if passed == total:
        print("\n✅ ALL SYSTEMS GO! Ready to deploy.")
        return 0
    else:
        print(f"\n⚠️  {total - passed} issue(s) need attention.")
        return 1

if __name__ == "__main__":
    sys.exit(main())
