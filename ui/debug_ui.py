from playwright.sync_api import sync_playwright
import time

def run():
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page()
        
        errors = []
        page.on("pageerror", lambda err: errors.append(f"Page Error: {err}"))
        page.on("console", lambda msg: errors.append(f"Console {msg.type}: {msg.text}") if msg.type in ['error', 'warning'] else None)
        
        page.goto("http://localhost:8000")
        time.sleep(2)
        
        print("Captured Logs/Errors:")
        for e in errors:
            print(e)
            
        browser.close()

if __name__ == "__main__":
    run()
