"""Media transforms used by the data-generating process and, later, the spend simulator."""

import numpy as np


def geometric_adstock(spend: np.ndarray, theta: float) -> np.ndarray:
    """Carry over a share `theta` of last week's adstocked spend into this week."""
    if not 0.0 <= theta < 1.0:
        raise ValueError("theta must be in [0, 1)")
    out = np.zeros_like(spend, dtype=float)
    carry = 0.0
    for t, x in enumerate(spend):
        carry = x + theta * carry
        out[t] = carry
    return out


def hill(x: np.ndarray, k: float, shape: float) -> np.ndarray:
    """Hill saturation in [0, 1): returns 0.5 at x == k."""
    if k <= 0 or shape <= 0:
        raise ValueError("k and shape must be positive")
    x = np.clip(np.asarray(x, dtype=float), 0.0, None)
    xs = x ** shape
    return xs / (xs + k ** shape)


def media_response(spend: np.ndarray, beta: float, theta: float, k: float, shape: float) -> np.ndarray:
    """Weekly contribution of one channel in one market."""
    return beta * hill(geometric_adstock(spend, theta), k, shape)
