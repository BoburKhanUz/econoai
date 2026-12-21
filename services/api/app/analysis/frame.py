"""Column selection and numeric preparation shared by the tools."""

import numpy as np
import pandas as pd

from app.analysis.types import AnalysisError

MIN_OBS = 5


def require_columns(df: pd.DataFrame, cols: list[str]) -> None:
    missing = [c for c in cols if c not in df.columns]
    if missing:
        raise AnalysisError(f"Ustun topilmadi: {', '.join(missing)}")


def numeric_frame(df: pd.DataFrame, cols: list[str]) -> pd.DataFrame:
    """Selected columns as floats; non-numeric columns are an error (no silent coercion)."""
    require_columns(df, cols)
    bad = [c for c in cols if not pd.api.types.is_numeric_dtype(df[c])]
    if bad:
        raise AnalysisError(
            f"Raqamli bo‘lmagan ustun: {', '.join(bad)}. Bu tahlil faqat raqamli ustunlar bilan ishlaydi."
        )
    data = df[cols].astype("float64")
    inf = [c for c in cols if np.isinf(data[c]).any()]
    if inf:
        raise AnalysisError(
            f"Cheksiz qiymat (inf) bor: {', '.join(inf)}. Bunday qiymatlarni tuzating yoki olib tashlang."
        )
    return data


def complete_rows(data: pd.DataFrame, min_obs: int = MIN_OBS) -> tuple[pd.DataFrame, int]:
    """Drop rows with missing values; returns (data, dropped_count)."""
    clean = data.dropna()
    dropped = len(data) - len(clean)
    if len(clean) < min_obs:
        raise AnalysisError(
            f"Kuzatuvlar juda kam: bo‘sh qiymatlarsiz {len(clean)} ta qator qoldi (kamida {min_obs} kerak)."
        )
    return clean, dropped
