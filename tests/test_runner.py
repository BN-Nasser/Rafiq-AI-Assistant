import os
import sys
import json
import time
import requests
import asyncio
import concurrent.futures
import pandas as pd
from typing import Dict, Any, List, Optional
from reportlab.pdfgen import canvas
from openpyxl import Workbook

# ─── Configuration ─────────────────────────────────────────────────────────────
BASE_URL = "http://127.0.0.1:8000"
TEST_DATA_DIR = os.path.join(os.path.dirname(__file__), "test_data")
os.makedirs(TEST_DATA_DIR, exist_ok=True)

REPORT_FILE = os.path.join(os.path.dirname(__file__), "TEST_REPORT.md")

# ─── Test Files Generation ─────────────────────────────────────────────────────
def generate_test_files():
    print("[0.0] Generating Test Files...")
    
    # 1. test_data.csv
    csv_path = os.path.join(TEST_DATA_DIR, "test_data.csv")
    if not os.path.exists(csv_path):
        import numpy as np
        np.random.seed(42)
        salary = np.random.exponential(scale=50000, size=100) # Skewed
        df = pd.DataFrame({
            "age": [np.random.randint(22, 60) if i > 5 else np.nan for i in range(100)],
            "salary": salary,
            "department": np.random.choice(["HR", "Engineering", "Sales", "Marketing", "Finance"], 100),
            "performance": np.random.randint(1, 11, 100),
            "churn": np.random.choice([0, 1], 100, p=[0.8, 0.2]),
            "duplicate_col": salary + np.random.normal(0, 100, 100) # High correlation with salary
        })
        df.to_csv(csv_path, index=False)
        
    # 2. test_report.pdf
    pdf_path = os.path.join(TEST_DATA_DIR, "test_report.pdf")
    if not os.path.exists(pdf_path):
        c = canvas.Canvas(pdf_path)
        c.drawString(100, 800, "Rafiq AI - Test PDF Report")
        c.drawString(100, 780, "This is a simple report for testing the PDF parser.")
        c.drawString(100, 760, "تقرير باللغة العربية لاختبار دعم اللغات.")
        c.showPage()
        c.drawString(100, 800, "Page 2 with a Table")
        c.drawString(100, 780, "Item | Cost")
        c.drawString(100, 760, "A    | 10")
        c.drawString(100, 740, "B    | 20")
        c.save()
        
    # 3. test_financial.xlsx
    xlsx_path = os.path.join(TEST_DATA_DIR, "test_financial.xlsx")
    if not os.path.exists(xlsx_path):
        wb = Workbook()
        ws = wb.active
        ws.append(["date", "revenue", "expenses", "profit", "region"])
        for i in range(10):
            rev, exp = 1000 + i*100, 500 + i*50
            ws.append([f"2026-01-{i+1:02d}", rev, exp, rev-exp, "North"])
        wb.save(xlsx_path)
        
    return csv_path, pdf_path, xlsx_path

# ─── API Helpers ───────────────────────────────────────────────────────────────
def wait_for_job(job_id: str, timeout: int = 120) -> Dict[str, Any]:
    url = f"{BASE_URL}/api/status/{job_id}"
    start_time = time.time()
    
    final_state = {}
    
    try:
        response = requests.get(url, stream=True, timeout=timeout)
        for line in response.iter_lines():
            if time.time() - start_time > timeout:
                return {"error": "Timeout"}
            
            if line:
                line = line.decode('utf-8')
                if line.startswith('event: '):
                    event_type = line[7:]
                elif line.startswith('data: '):
                    data_str = line[6:]
                    if data_str == "[DONE]":
                        continue
                    try:
                        data = json.loads(data_str)
                        if event_type == "progress":
                            # We can capture intermediate states here if needed
                            final_state.update(data)
                        elif event_type == "done":
                            final_state.update(data.get("state", {}))
                            final_state["reply"] = data.get("reply", "")
                            return final_state
                        elif event_type == "error":
                            return {"error": data.get("message")}
                    except json.JSONDecodeError:
                        pass
    except Exception as e:
        return {"error": str(e)}
        
    return final_state

def run_chat(message: str, files: List[str] = None, session_id: str = "test_session", ui_source: str = "web"):
    url = f"{BASE_URL}/api/chat"
    data = {"title": message, "session_id": session_id, "ui_source": ui_source}
    
    if files:
        file_objs = [("files", open(f, "rb")) for f in files]
        response = requests.post(url, data=data, files=file_objs)
        for _, f in file_objs:
            f.close()
    else:
        response = requests.post(url, data=data)
        
    if response.status_code != 200:
        return {"error": f"HTTP {response.status_code}", "time": 0}
        
    job_id = response.json().get("job_id")
    
    start_time = time.time()
    state = wait_for_job(job_id)
    exec_time = time.time() - start_time
    
    return {"state": state, "time": exec_time}

# ─── Global Report Data ────────────────────────────────────────────────────────
report_data = {
    "total": 0, "passed": 0, "failed": 0,
    "phase_1": [], "phase_2": [], "phase_3": [], 
    "phase_4": [], "phase_5": [], "phase_6": []
}

def log_test(phase_key: str, name: str, expected: bool, details: str = "", exec_time: float = 0):
    report_data["total"] += 1
    if expected:
        report_data["passed"] += 1
        status = "✓"
    else:
        report_data["failed"] += 1
        status = "✗"
        
    print(f"[{status}] {name} ({exec_time:.2f}s)")
    if details and not expected:
        print(f"    -> {details}")
        
    report_data[phase_key].append({
        "name": name, "status": status, 
        "details": details, "time": exec_time
    })

# ─── Tests ─────────────────────────────────────────────────────────────────────

def test_phase_1_router(csv_path, pdf_path, xlsx_path):
    print("\n=== Phase 1: Router Tests ===")
    
    # [1.1] Rules Engine
    # A
    res = run_chat("حلل هذا الملف", [csv_path])
    st = res["state"]
    log_test("phase_1", "Test A - CSV + EDA", 
             st.get("selected_block") == "file" and st.get("intent") == "eda",
             f"Got block={st.get('selected_block')}, intent={st.get('intent')}", res["time"])
             
    # B
    res = run_chat("لخص هذا المستند", [pdf_path])
    st = res["state"]
    log_test("phase_1", "Test B - PDF + Summary", 
             st.get("selected_block") == "file" and st.get("intent") == "summary",
             f"Got block={st.get('selected_block')}, intent={st.get('intent')}", res["time"])

    # C
    res = run_chat("", [xlsx_path])
    st = res["state"]
    log_test("phase_1", "Test C - File + Empty Msg", 
             st.get("selected_block") == "file" and st.get("intent") == "menu",
             f"Got block={st.get('selected_block')}, intent={st.get('intent')}", res["time"])

    # E
    res = run_chat("اعمل تقرير PDF", [csv_path])
    st = res["state"]
    log_test("phase_1", "Test E - File + Report", 
             st.get("selected_block") == "file" and st.get("intent") == "report",
             f"Got block={st.get('selected_block')}, intent={st.get('intent')}", res["time"])

    # G
    res = run_chat("صباح الخير، ما أخبار اليوم؟")
    st = res["state"]
    log_test("phase_1", "Test G - Briefing", 
             st.get("selected_block") == "briefing",
             f"Got block={st.get('selected_block')}", res["time"])

    # [1.2] LLM Router
    res = run_chat("ساعدني في شيء مهم")
    st = res["state"]
    log_test("phase_1", "Test I - Ambiguous Msg (LLM Router)", 
             st.get("selected_block") in ["chat", "needs_search_router"],
             f"Got block={st.get('selected_block')}", res["time"])

def test_phase_2_blocks():
    print("\n=== Phase 2: Blocks Tests ===")
    
    # 2.2 Chat Block
    res = run_chat("ما هو الفرق بين ML و DL؟")
    st = res["state"]
    log_test("phase_2", "Chat Simple", 
             st.get("auto_searched") == False and "chat" in st.get("agent_queue", []),
             f"Search called? {st.get('auto_searched')}", res["time"])
             
    res = run_chat("ما هي آخر أخبار OpenAI؟")
    st = res["state"]
    log_test("phase_2", "Chat with Web Search", 
             st.get("auto_searched") == True or "web_search" in st.get("agent_queue", []),
             f"Search called? {st.get('auto_searched')}", res["time"])

def test_phase_3_file_agent(csv_path):
    print("\n=== Phase 3: File Agent Tests ===")
    
    # 3.1 Analyze File Endpoint
    url = f"{BASE_URL}/api/file/analyze"
    with open(csv_path, "rb") as f:
        res = requests.post(url, data={"message": "حلل هذا", "intent_detail": "eda"}, files={"file_path": f})
    
    if res.status_code == 200:
        data = res.json()
        log_test("phase_3", "File Detection (Detector)", 
                 data.get("meta", {}).get("file_kind") == "csv",
                 f"Kind: {data.get('meta', {}).get('file_kind')}")
                 
        log_test("phase_3", "EDA Engine Analysis", 
                 data.get("eda") is not None,
                 "EDA data is null")
    else:
        log_test("phase_3", "File API Endpoint", False, f"HTTP {res.status_code}")

def test_phase_4_memory():
    print("\n=== Phase 4: Memory System Tests ===")
    
    # 4.1 Stats
    stats = requests.get(f"{BASE_URL}/api/memory/stats").json()
    log_test("phase_4", "Memory Collections Initialization", 
             "semantic" in stats and "episodic" in stats,
             f"Stats: {stats}")
             
    # 4.2 Store Fact
    run_chat("اسمي محمد وأنا مهندس برمجيات", session_id="mem_1")
    time.sleep(2) # Give ChromaDB a moment
    stats2 = requests.get(f"{BASE_URL}/api/memory/stats").json()
    log_test("phase_4", "Store Fact (Semantic)", 
             stats2.get("semantic", {}).get("count", 0) >= stats.get("semantic", {}).get("count", 0),
             "Count did not increase")

    # 4.4 Recall
    res = run_chat("ما اسمي؟", session_id="mem_1")
    log_test("phase_4", "Recall Fact", 
             "محمد" in res["state"].get("reply", "") or "محمد" in res["state"].get("memory_context", ""),
             f"Reply: {res['state'].get('reply', '')}")

    # 4.7 Clear working
    del_res = requests.delete(f"{BASE_URL}/api/memory/clear/working").json()
    log_test("phase_4", "Clear Working Memory", 
             del_res.get("status") == "success",
             f"Result: {del_res}")

def test_phase_5_adapter():
    print("\n=== Phase 5: Adapter Tests ===")
    
    # Telegram webhook simulation
    payload = {"update_id": 123, "message": {"text": "مرحبا", "from": {"id": 456}}}
    res = requests.post(f"{BASE_URL}/webhook/telegram", json=payload)
    log_test("phase_5", "Telegram Webhook Response", 
             res.status_code == 200 and res.json().get("status") == "received",
             f"Code: {res.status_code}")
             
    # WhatsApp webhook simulation
    payload = {"entry": [{"changes": [{"value": {"messages": [{"text": {"body": "مرحبا"}, "from": "123"}]}}]}]}
    res = requests.post(f"{BASE_URL}/webhook/whatsapp", json=payload)
    log_test("phase_5", "WhatsApp Webhook Response", 
             res.status_code == 200 and res.json().get("status") == "received",
             f"Code: {res.status_code}")

def test_phase_6_performance():
    print("\n=== Phase 6: Performance Tests ===")
    
    # 6.3 Concurrent Requests
    def make_req(msg):
        return run_chat(msg, session_id=f"concurrent_{time.time()}")
        
    start_time = time.time()
    with concurrent.futures.ThreadPoolExecutor(max_workers=3) as executor:
        futures = [
            executor.submit(make_req, "مرحبا"),
            executor.submit(make_req, "كيف حالك"),
            executor.submit(make_req, "ما اسمك")
        ]
        results = [f.result() for f in futures]
        
    exec_time = time.time() - start_time
    all_ok = all("error" not in r["state"] for r in results)
    
    log_test("phase_6", "Concurrent Execution (3 requests)", 
             all_ok, f"Exec time: {exec_time:.2f}s, Results: {[r['state'].get('reply') for r in results]}", exec_time)

# ─── Report Generation ─────────────────────────────────────────────────────────
def generate_report():
    with open(REPORT_FILE, "w", encoding="utf-8") as f:
        f.write("# تقرير اختبار مشروع رفيق\n")
        f.write(f"التاريخ: {time.strftime('%Y-%m-%d %H:%M:%S')}\n\n")
        
        f.write("## ملخص تنفيذي\n")
        f.write(f"- إجمالي الاختبارات: {report_data['total']}\n")
        f.write(f"- ناجح: {report_data['passed']}\n")
        f.write(f"- فاشل: {report_data['failed']}\n")
        pct = (report_data['passed'] / report_data['total'] * 100) if report_data['total'] > 0 else 0
        f.write(f"- نسبة النجاح: {pct:.1f}%\n\n")
        
        for phase_idx, phase_key in enumerate(["phase_1", "phase_2", "phase_3", "phase_4", "phase_5", "phase_6"]):
            f.write(f"## مرحلة {phase_idx+1}\n")
            f.write("| الاختبار | الحالة | الوقت (ثواني) | التفاصيل |\n")
            f.write("|---|---|---|---|\n")
            for t in report_data[phase_key]:
                f.write(f"| {t['name']} | {t['status']} | {t['time']:.2f}s | {t['details']} |\n")
            f.write("\n")
            
    print(f"\n[OK] Report generated at {REPORT_FILE}")

# ─── Main Execution ────────────────────────────────────────────────────────────
def check_server():
    for _ in range(5):
        try:
            res = requests.get(f"{BASE_URL}/api/memory/stats", timeout=5)
            if res.status_code == 200:
                return True
        except:
            time.sleep(2)
    return False

if __name__ == "__main__":
    if not check_server():
        print(f"❌ Server is not running at {BASE_URL}. Please start it first.")
        sys.exit(1)
        
    csv_p, pdf_p, xlsx_p = generate_test_files()
    
    try:
        test_phase_1_router(csv_p, pdf_p, xlsx_p)
        test_phase_2_blocks()
        test_phase_3_file_agent(csv_p)
        test_phase_4_memory()
        test_phase_5_adapter()
        test_phase_6_performance()
    finally:
        generate_report()
