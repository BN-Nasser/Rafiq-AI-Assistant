import os
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import matplotlib.pyplot as plt
from typing import Dict, Any

class AnalysisTool:
    """Ultra-professional Data Analysis Tool using Plotly and Pandas."""
    
    def __init__(self, output_dir: str = "data/analysis"):
        self.output_dir = output_dir
        if not os.path.exists(self.output_dir):
            os.makedirs(self.output_dir)

    def run_eda(self, file_path: str) -> Dict[str, Any]:
        """Performs advanced EDA and returns a summary + paths to professional charts."""
        try:
            ext = os.path.splitext(file_path)[1].lower()
            if ext == '.csv':
                df = pd.read_csv(file_path)
            elif ext in ['.xls', '.xlsx']:
                df = pd.read_excel(file_path)
            else:
                return {"error": f"Unsupported file type for analysis: {ext}"}

            # 1. Advanced Summary Statistics
            summary = {
                "rows": len(df),
                "cols": len(df.columns),
                "column_names": list(df.columns),
                "null_counts": df.isnull().sum().to_dict(),
                "dtypes": df.dtypes.apply(lambda x: str(x)).to_dict(),
                "description": df.describe(include='all').to_dict()
            }

            # 2. Generate Professional Visualizations
            charts = []
            
            # Dark Theme Configuration for Plotly
            template = "plotly_dark"
            color_sequence = ["#818cf8", "#c084fc", "#34d399", "#fb7185", "#fbbf24"]

            # Numerical columns
            num_cols = df.select_dtypes(include=['number']).columns.tolist()
            
            # Feature 1: Distribution of key numeric column
            if num_cols:
                target_col = num_cols[0]
                fig = px.histogram(
                    df, x=target_col, 
                    title=f'Advanced Distribution Analysis: {target_col}',
                    template=template,
                    color_discrete_sequence=[color_sequence[0]],
                    marginal="box", # Add box plot on top
                    nbins=30
                )
                fig.update_layout(
                    font_family="Inter, sans-serif",
                    title_font_size=20,
                    paper_bgcolor='rgba(0,0,0,0)',
                    plot_bgcolor='rgba(0,0,0,0)'
                )
                path = os.path.join(self.output_dir, f"dist_{target_col}_{os.getpid()}.png")
                fig.write_image(path, engine="kaleido", scale=2) # High quality export
                charts.append(path)

            # Feature 2: Correlation Heatmap (Professional)
            if len(num_cols) >= 2:
                corr = df[num_cols].corr()
                fig = px.imshow(
                    corr,
                    text_auto=True,
                    aspect="auto",
                    title="Inter-variable Correlation Matrix",
                    template=template,
                    color_continuous_scale="RdBu_r"
                )
                fig.update_layout(
                    paper_bgcolor='rgba(0,0,0,0)',
                    plot_bgcolor='rgba(0,0,0,0)'
                )
                path = os.path.join(self.output_dir, f"correlation_{os.getpid()}.png")
                fig.write_image(path, engine="kaleido", scale=2)
                charts.append(path)

            # Feature 3: Pair Plot or Scatter for top 2 features
            if len(num_cols) >= 2:
                fig = px.scatter(
                    df, x=num_cols[0], y=num_cols[1],
                    title=f'Relationship: {num_cols[0]} vs {num_cols[1]}',
                    template=template,
                    color_discrete_sequence=[color_sequence[1]],
                    trendline="ols" # Add trend line
                )
                fig.update_layout(
                    paper_bgcolor='rgba(0,0,0,0)',
                    plot_bgcolor='rgba(0,0,0,0)'
                )
                path = os.path.join(self.output_dir, f"scatter_{os.getpid()}.png")
                fig.write_image(path, engine="kaleido", scale=2)
                charts.append(path)

            return {
                "summary": summary,
                "charts": charts,
                "text_report": self._generate_text_report(summary)
            }

        except Exception as e:
            return {"error": str(e)}

    def _generate_text_report(self, summary: dict) -> str:
        report = f"### 💎 Advanced Intelligence Analysis Report\n\n"
        report += f"Structural overview of the dataset **{summary['rows']} rows** and **{summary['cols']} dimensions**.\n\n"
        
        report += "#### 📋 Feature Engineering Metadata\n"
        for col in summary['column_names']:
            nulls = summary['null_counts'].get(col, 0)
            dtype = summary['dtypes'].get(col, 'unknown')
            status = "✅ Clean" if nulls == 0 else f"⚠️ {nulls} missing"
            report += f"- **{col}** (`{dtype}`): {status}\n"
            
        report += "\n\nI have generated high-fidelity visualizations below to help you understand the underlying patterns."
        return report
