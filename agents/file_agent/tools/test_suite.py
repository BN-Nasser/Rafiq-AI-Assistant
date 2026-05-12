
import os
import sys

# Ensure project root is in path
sys.path.append(os.getcwd())

from agents.file_agent.core import FileAgent

def test_analysis():
    agent = FileAgent()
    
    # 1. Test CSV Analysis (EDA)
    csv_file = "./data/uploads/b840a1fb-24f3-417d-ac65-a318f6c9be59_Bankloan_Cleanedv1.csv"
    if os.path.exists(csv_file):
        print(f"\n--- Testing CSV Analysis: {csv_file} ---")
        result = agent.analyze_file(csv_file, "حلل بيانات القروض")
        print(f"File Kind detected: {result.kind}")
        print(f"Metadata - Rows: {result.meta.rows}, Cols: {result.meta.columns}")
        if result.eda_result:
            print(f"EDA Insights found: {len(result.eda_result.insights)}")
            for insight in result.eda_result.insights[:3]:
                print(f" - [{insight.severity.upper()}] {insight.column}: {insight.message}")
            print(f"Report HTML generated (first 100 chars): {result.eda_result.report_html[:100]}...")
        if result.error:
            print(f"Error encountered: {result.error}")
    else:
        print(f"Skipping CSV test: {csv_file} not found.")

    # 2. Test PDF Analysis (Parsing & Lang Detection)
    pdf_file = "./data/reports/rafiq_report_2026_04_30_20260430_161344.pdf"
    if os.path.exists(pdf_file):
        print(f"\n--- Testing PDF Analysis: {pdf_file} ---")
        result = agent.analyze_file(pdf_file, "استخرج الجداول والنصوص")
        print(f"File Kind detected: {result.kind}")
        print(f"Metadata - Pages: {result.meta.pages}, Detected Language: {result.meta.language}")
        if result.pdf_content:
            print(f"Text length: {len(result.pdf_content.text)} characters")
            print(f"Tables found: {len(result.pdf_content.tables)}")
            if result.pdf_content.tables:
                print(f"First Table Preview (first row):\n{result.pdf_content.tables[0].head(1)}")
        if result.error:
            print(f"Error encountered: {result.error}")
    else:
        print(f"Skipping PDF test: {pdf_file} not found.")

if __name__ == "__main__":
    test_analysis()
