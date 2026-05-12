# مستخرج من ydata-profiling — معدّل لمشروع رفيق
# المصدر الأصلي: https://github.com/ydataai/ydata-profiling
# الترخيص: MIT License

from typing import List, Dict, Any

class AlertType:
    HIGH_CARDINALITY = "HIGH_CARDINALITY"
    SKEWED = "SKEWED"
    CORRELATED = "CORRELATED"
    MISSING = "MISSING"
    CONSTANT = "CONSTANT"
    ZEROES = "ZEROES"

def generate_column_alerts(col_name: str, stats: Dict[str, Any]) -> List[Dict[str, str]]:
    """
    Generate alerts for a specific column based on its statistics.
    """
    alerts = []
    
    # Missing values
    p_missing = stats.get("p_missing", 0)
    if p_missing > 0.05: # More than 5% missing
        alerts.append({
            "type": AlertType.MISSING,
            "column": col_name,
            "severity": "high" if p_missing > 0.5 else "medium",
            "message": f"Column has {p_missing*100:.1f}% missing values."
        })
        
    # Skewness
    skewness = stats.get("skewness", 0)
    if abs(skewness) > 1.5:
        alerts.append({
            "type": AlertType.SKEWED,
            "column": col_name,
            "severity": "medium",
            "message": f"Column is highly skewed (skewness: {skewness:.2f})."
        })
        
    # Constant values (zero variance implies min == max)
    if "min" in stats and "max" in stats and stats["min"] == stats["max"]:
        alerts.append({
            "type": AlertType.CONSTANT,
            "column": col_name,
            "severity": "high",
            "message": "Column has a constant value."
        })
        
    return alerts

def generate_correlation_alerts(correlations: Dict[str, float]) -> List[Dict[str, str]]:
    """
    Generate alerts for highly correlated columns.
    """
    alerts = []
    for pair, val in correlations.items():
        if abs(val) > 0.85:
            alerts.append({
                "type": AlertType.CORRELATED,
                "column": pair,
                "severity": "high" if abs(val) > 0.95 else "medium",
                "message": f"Highly correlated columns ({val:.2f}). Consider dropping one to reduce multi-collinearity."
            })
    return alerts

def run_alerts_engine(stats_results: Dict[str, Any]) -> List[Dict[str, str]]:
    """
    Main entry point to evaluate all statistics and generate a comprehensive list of alerts.
    """
    all_alerts = []
    
    # Check column-level stats
    columns_stats = stats_results.get("columns", {})
    for col, stats in columns_stats.items():
        all_alerts.extend(generate_column_alerts(col, stats))
        
    # Check correlations
    corrs = stats_results.get("correlations", {})
    all_alerts.extend(generate_correlation_alerts(corrs))
    
    return all_alerts
