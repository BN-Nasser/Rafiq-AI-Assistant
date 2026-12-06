import logging
from bs4 import BeautifulSoup

logger = logging.getLogger(__name__)

def run_browser(action: str, url: str = None, selector: str = None, text: str = None):
    """
    Executes a browser action using Playwright (CDP) for interactive web surfing.
    Extracts text for text-based local LLMs, allowing them to 'see' the page without a Vision model.
    """
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        return "Error: Playwright is not installed. Please run: pip install playwright bs4 && playwright install chromium"

    logger.info(f"BROWSER_ACTION: {action} on {url if url else ''}")

    try:
        with sync_playwright() as p:
            # Use real Google Chrome if available, fallback to chromium if not found
            try:
                browser = p.chromium.launch(
                    headless=False, 
                    channel="chrome", 
                    args=[
                        "--disable-blink-features=AutomationControlled",
                        "--no-sandbox",
                        "--disable-infobars"
                    ]
                )
            except Exception:
                logger.info("Chrome channel not found, falling back to standard Chromium.")
                browser = p.chromium.launch(
                    headless=False,
                    args=[
                        "--disable-blink-features=AutomationControlled",
                        "--no-sandbox",
                        "--disable-infobars"
                    ]
                )
            
            # Realistic User Agent
            user_agent = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36"
            context = browser.new_context(user_agent=user_agent)
            
            # Stealth: Hide webdriver property
            context.add_init_script("Object.defineProperty(navigator, 'webdriver', {get: () => undefined})")
            
            page = context.new_page()

            try:
                # Ensure we have a valid URL or default to Google if trying to search/type
                if not url and (action in ["type", "click"]):
                    url = "https://www.google.com"

                if url:
                    logger.info(f"Navigating to {url}...")
                    page.goto(url, timeout=30000, wait_until="domcontentloaded")
                    # Extra wait for dynamic content
                    page.wait_for_timeout(2000)

                if action == "navigate":
                    pass 
                elif action == "click":
                    if selector:
                        page.wait_for_selector(selector, timeout=10000)
                        page.locator(selector).click()
                elif action == "type":
                    if text:
                        # If no selector, try common search box selectors
                        target_selector = selector
                        if not target_selector:
                            for s in ["textarea[name='q']", "input[name='q']", "[title='Search']", "input[type='text']"]:
                                try:
                                    if page.locator(s).is_visible(timeout=2000):
                                        target_selector = s
                                        break
                                except Exception: continue
                        
                        if target_selector:
                            logger.info(f"Typing into {target_selector}...")
                            page.wait_for_selector(target_selector, timeout=10000)
                            page.locator(target_selector).fill(text)
                            page.keyboard.press("Enter") # Auto-submit search
                            page.wait_for_timeout(3000) # Wait for results
                
                # Extract content
                html = page.content()
                
                # Convert HTML to clean text
                soup = BeautifulSoup(html, "html.parser")
                for script in soup(["script", "style"]):
                    script.extract()
                text_content = soup.get_text(separator='\n', strip=True)
                
                if len(text_content) > 6000:
                    text_content = text_content[:6000] + "\n... [TRUNCATED]"

                return f"Page Content Snippet:\n{text_content}"
            finally:
                browser.close()
    except Exception as e:
        logger.error(f"Browser error: {e}")
        return f"Browser Error: {str(e)}"
