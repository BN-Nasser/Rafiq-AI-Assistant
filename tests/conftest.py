import os
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from openpyxl import Workbook
from reportlab.pdfgen import canvas


ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)


@pytest.fixture(scope="session")
def test_data_paths():
    test_data_dir = Path(__file__).parent / "test_data"
    test_data_dir.mkdir(parents=True, exist_ok=True)

    csv_path = test_data_dir / "test_data.csv"
    if not csv_path.exists():
        np.random.seed(42)
        salary = np.random.exponential(scale=50000, size=100)
        df = pd.DataFrame({
            "age": [np.random.randint(22, 60) if i > 5 else np.nan for i in range(100)],
            "salary": salary,
            "department": np.random.choice(["HR", "Engineering", "Sales", "Marketing", "Finance"], 100),
            "performance": np.random.randint(1, 11, 100),
            "churn": np.random.choice([0, 1], 100, p=[0.8, 0.2]),
            "duplicate_col": salary + np.random.normal(0, 100, 100),
        })
        df.to_csv(csv_path, index=False)

    pdf_path = test_data_dir / "test_report.pdf"
    if not pdf_path.exists():
        pdf = canvas.Canvas(str(pdf_path))
        pdf.drawString(100, 800, "Rafiq AI - Test PDF Report")
        pdf.drawString(100, 780, "This is a simple report for testing the PDF parser.")
        pdf.drawString(100, 760, "تقرير باللغة العربية لاختبار دعم اللغات.")
        pdf.showPage()
        pdf.drawString(100, 800, "Page 2 with a Table")
        pdf.drawString(100, 780, "Item | Cost")
        pdf.drawString(100, 760, "A    | 10")
        pdf.drawString(100, 740, "B    | 20")
        pdf.save()

    xlsx_path = test_data_dir / "test_financial.xlsx"
    if not xlsx_path.exists():
        workbook = Workbook()
        worksheet = workbook.active
        worksheet.append(["date", "revenue", "expenses", "profit", "region"])
        for index in range(10):
            revenue, expenses = 1000 + index * 100, 500 + index * 50
            worksheet.append([f"2026-01-{index + 1:02d}", revenue, expenses, revenue - expenses, "North"])
        workbook.save(xlsx_path)

    return str(csv_path), str(pdf_path), str(xlsx_path)


@pytest.fixture(scope="session")
def csv_path(test_data_paths):
    return test_data_paths[0]


@pytest.fixture(scope="session")
def pdf_path(test_data_paths):
    return test_data_paths[1]


@pytest.fixture(scope="session")
def xlsx_path(test_data_paths):
    return test_data_paths[2]
