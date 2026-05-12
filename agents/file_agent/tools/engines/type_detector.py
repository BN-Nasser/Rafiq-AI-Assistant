# مستخرج من sweetviz — معدّل لمشروع رفيق
# المصدر الأصلي: https://github.com/fbdesignpro/sweetviz
# الترخيص: MIT License

import pandas as pd
from typing import Dict, Any

class FeatureType:
    NUMERIC = "NUMERIC"
    CATEGORICAL = "CATEGORICAL"
    TEXT = "TEXT"
    BOOLEAN = "BOOLEAN"
    DATETIME = "DATETIME"
    UNKNOWN = "UNKNOWN"

def detect_column_type(series: pd.Series) -> str:
    """
    Detects the Sweetviz-style data type of a Pandas Series.
    """
    if series.empty:
        return FeatureType.UNKNOWN
        
    dtype = str(series.dtype).lower()
    
    # Boolean
    if "bool" in dtype or set(series.dropna().unique()).issubset({0, 1, True, False, "0", "1", "True", "False"}):
        return FeatureType.BOOLEAN
        
    # DateTime
    if "datetime" in dtype or "timedelta" in dtype:
        return FeatureType.DATETIME
        
    # Numeric
    if pd.api.types.is_numeric_dtype(series):
        # If it has very few unique values, it might be categorical masquerading as numeric
        unique_count = series.nunique()
        if unique_count <= 10 and len(series) > 50:
            return FeatureType.CATEGORICAL
        return FeatureType.NUMERIC
        
    # Object / String
    if "object" in dtype or "string" in dtype or "category" in dtype:
        unique_count = series.nunique()
        total_count = len(series.dropna())
        
        # If the number of unique values is relatively small, it's categorical
        if total_count > 0 and (unique_count / total_count < 0.2 or unique_count <= 50):
            return FeatureType.CATEGORICAL
            
        return FeatureType.TEXT
        
    return FeatureType.UNKNOWN

def extract_feature_characteristics(series: pd.Series, feature_type: str) -> Dict[str, Any]:
    """
    Extract min, max, unique counts based on detected feature type.
    """
    characteristics = {
        "type": feature_type,
        "n_unique": int(series.nunique())
    }
    
    if feature_type in [FeatureType.NUMERIC, FeatureType.DATETIME]:
        clean_series = series.dropna()
        if not clean_series.empty:
            characteristics["min"] = str(clean_series.min())
            characteristics["max"] = str(clean_series.max())
            
    if feature_type == FeatureType.CATEGORICAL:
        # Get top 3 categories
        top_cats = series.value_counts().head(3).to_dict()
        characteristics["top_categories"] = {str(k): int(v) for k, v in top_cats.items()}
        
    return characteristics

def run_type_detector(df: pd.DataFrame) -> Dict[str, Dict[str, Any]]:
    """
    Main entry point for Sweetviz-inspired type detection.
    """
    results = {}
    for col in df.columns:
        series = df[col]
        ftype = detect_column_type(series)
        results[col] = extract_feature_characteristics(series, ftype)
        
    return results
