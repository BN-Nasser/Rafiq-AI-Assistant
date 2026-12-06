# مستخرج من ydata-profiling — معدّل لمشروع رفيق
# المصدر الأصلي: https://github.com/ydataai/ydata-profiling
# الترخيص: MIT License

import pandas as pd
import numpy as np
from typing import Dict, Any, Union

def calculate_missing(series: pd.Series) -> Dict[str, Union[int, float]]:
    """
    Calculate missing values and their percentage for a given Pandas Series.
    """
    n_missing = int(series.isnull().sum())
    n_total = len(series)
    p_missing = float(n_missing / n_total) if n_total > 0 else 0.0
    
    return {
        "n_missing": n_missing,
        "p_missing": p_missing
    }

def calculate_statistics(series: pd.Series) -> Dict[str, Any]:
    """
    Calculate basic descriptive statistics (mean, std, skewness, kurtosis) 
    for a numeric Pandas Series.
    """
    stats = {}
    if pd.api.types.is_numeric_dtype(series):
        # Dropna for statistical calculations
        clean_series = series.dropna()
        if not clean_series.empty:
            stats["mean"] = float(clean_series.mean())
            stats["std"] = float(clean_series.std())
            stats["min"] = float(clean_series.min())
            stats["max"] = float(clean_series.max())
            
            # Skewness and Kurtosis require at least 3 values usually, but pandas handles it gracefully
            try:
                stats["skewness"] = float(clean_series.skew())
            except Exception:
                stats["skewness"] = 0.0
                
            try:
                stats["kurtosis"] = float(clean_series.kurt())
            except Exception:
                stats["kurtosis"] = 0.0
    return stats

def compute_correlations(df: pd.DataFrame, method: str = 'pearson') -> Dict[str, float]:
    """
    Compute correlations between numerical columns in the dataframe.
    Returns a flattened dictionary of column pairs and their correlation score.
    """
    num_df = df.select_dtypes(include=[np.number])
    if num_df.empty or len(num_df.columns) < 2:
        return {}
        
    corr_matrix = num_df.corr(method=method)
    correlations = {}
    
    # Flatten the matrix and avoid duplicate pairs (i, j) vs (j, i)
    cols = corr_matrix.columns
    for i in range(len(cols)):
        for j in range(i + 1, len(cols)):
            col1 = cols[i]
            col2 = cols[j]
            val = corr_matrix.iloc[i, j]
            if not pd.isna(val):
                correlations[f"{col1} - {col2}"] = float(val)
                
    # Sort by absolute correlation descending
    return dict(sorted(correlations.items(), key=lambda item: abs(item[1]), reverse=True))

def run_statistics_engine(df: pd.DataFrame) -> Dict[str, Any]:
    """
    Main entry point for the statistics engine to process the entire dataframe.
    """
    results = {
        "columns": {},
        "correlations": compute_correlations(df)
    }
    
    for col in df.columns:
        series = df[col]
        col_stats = calculate_missing(series)
        col_stats.update(calculate_statistics(series))
        results["columns"][col] = col_stats
        
    return results
