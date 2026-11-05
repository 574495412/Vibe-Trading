"""Reject boolean and complex scalars before numerical price conversion.

Python and pandas can otherwise convert True/False to 1/0 or discard a
complex value's imaginary part. Missing values retain each caller's existing
semantics.
"""

import numpy as np
import pandas as pd


def reject_invalid_price_types(frame: pd.DataFrame, label: str) -> None:
    """Reject booleans and complex values, including in extension arrays."""
    for _, column in frame.items():
        if pd.api.types.is_bool_dtype(column.dtype):
            raise ValueError(f"{label} prices must not contain booleans")
        if pd.api.types.is_complex_dtype(column.dtype):
            raise ValueError(f"{label} prices must not contain complex values")
        # Inspect every nonnumeric extension dtype too: Categorical and Arrow
        # arrays can contain booleans or complex values without those dtypes.
        if not pd.api.types.is_numeric_dtype(column.dtype):
            for value in column.array:
                if isinstance(value, (bool, np.bool_)):
                    raise ValueError(f"{label} prices must not contain booleans")
                if isinstance(value, (complex, np.complexfloating)):
                    raise ValueError(f"{label} prices must not contain complex values")
