import openpyxl


class ExcelTool:
    def extract(self, file_path: str) -> str:
        workbook = openpyxl.load_workbook(file_path)
        blocks = []
        for sheet_name in workbook.sheetnames:
            worksheet = workbook[sheet_name]
            rows = []
            for row in worksheet.iter_rows(values_only=True):
                row_data = [str(cell) for cell in row if cell is not None]
                if row_data:
                    rows.append(" | ".join(row_data))
            blocks.append("[Sheet: " + sheet_name + "]\n" + "\n".join(rows))
        return "\n\n".join([b for b in blocks if b.strip()]).strip()
