import pandas as pd
import numpy as np
import scipy.stats as stats
from dataclasses import dataclass, field
from typing import Optional, List, Dict, Any
import logging

__all__ = ["Insight", "EDAResult", "run_eda"]

logger = logging.getLogger(__name__)

from agents.file_agent.tools.read_errors import (
    FILE_MOVED,
    READ_FAILED,
    read_failure_sentence,
)

@dataclass
class Insight:
    type: str
    column: str
    message: str
    severity: str

@dataclass
class EDAResult:
    stats: Dict[str, Dict[str, float]] = field(default_factory=dict)
    missing: Dict[str, Dict[str, float]] = field(default_factory=dict)
    correlations: List[Dict[str, Any]] = field(default_factory=list)
    outliers: Dict[str, int] = field(default_factory=dict)
    insights: List[Insight] = field(default_factory=list)
    recommendations: List[str] = field(default_factory=list)
    error: Optional[str] = None

def run_eda(
    df: pd.DataFrame, 
    target_col: Optional[str] = None, 
    feature_cols: Optional[List[str]] = None, 
    config: Optional[Dict[str, Any]] = None
) -> EDAResult:
    result = EDAResult()
    
    if df.empty:
        result.error = "DataFrame is empty"
        return result

    if feature_cols:
        existing_cols = [c for c in feature_cols if c in df.columns]
        if target_col and target_col in df.columns and target_col not in existing_cols:
            existing_cols.append(target_col)
        if existing_cols:
            df = df[existing_cols]

    total_rows = len(df)
    numeric_df = df.select_dtypes(include=[np.number])
    
    try:
        for col in df.columns:
            series = df[col]
            n_missing = series.isnull().sum()
            p_missing = n_missing / total_rows if total_rows > 0 else 0
            
            result.missing[col] = {
                "count": float(n_missing),
                "pct": float(p_missing)
            }
            
            if p_missing > 0.20:
                result.insights.append(Insight("missing", col, f"High missing ratio ({p_missing*100:.1f}%)", "high"))
            
            n_unique = series.nunique()
            if n_unique == 1:
                result.insights.append(Insight("constant", col, "Constant column — no useful information", "low"))
            elif total_rows > 0 and (n_unique / total_rows) > 0.95:
                result.insights.append(Insight("cardinality", col, "Extremely high cardinality", "medium"))
            
            if pd.api.types.is_numeric_dtype(series):
                clean_s = series.dropna()
                if not clean_s.empty:
                    result.stats[col] = {
                        "mean": float(clean_s.mean()),
                        "std": float(clean_s.std()),
                        "median": float(clean_s.median()),
                        "skewness": float(clean_s.skew()),
                        "kurtosis": float(clean_s.kurt())
                    }
                    
                    if abs(result.stats[col]["skewness"]) > 1.0:
                        result.insights.append(Insight("skewness", col, "Skewed distribution — log transform recommended", "medium"))
                    
                    # Outliers using IQR
                    Q1 = clean_s.quantile(0.25)
                    Q3 = clean_s.quantile(0.75)
                    IQR = Q3 - Q1
                    outlier_count = ((clean_s < (Q1 - 1.5 * IQR)) | (clean_s > (Q3 + 1.5 * IQR))).sum()
                    result.outliers[col] = int(outlier_count)
                    
                    if outlier_count > total_rows * 0.05:
                        result.insights.append(Insight("outlier", col, f"High outlier count ({outlier_count} values)", "medium"))

        if len(numeric_df.columns) >= 2:
            corr_matrix = numeric_df.corr().abs()
            upper_tri = corr_matrix.where(np.triu(np.ones(corr_matrix.shape), k=1).astype(bool))
            top_corrs = upper_tri.unstack().dropna().sort_values(ascending=False).head(10)
            
            for pair, val in top_corrs.items():
                col1, col2 = pair
                result.correlations.append({"pair": f"{col1} & {col2}", "value": float(val)})
                if val > 0.85:
                    result.insights.append(Insight("correlation", f"{col1} & {col2}", f"High correlation ({val:.2f}) — risk of multicollinearity", "high"))

        if sum(m["count"] for m in result.missing.values()) > 0:
            result.recommendations.append("Perform data imputation for missing values before training.")
        if sum(result.outliers.values()) > 0:
            result.recommendations.append("Handle outliers using Robust Scaling or Clipping.")

    except Exception as e:
        logger.error("EDA engine failed (%s)", type(e).__name__)
        result.error = read_failure_sentence(e)

    return result
