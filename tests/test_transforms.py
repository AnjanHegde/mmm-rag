import numpy as np
import pytest

from mmm_rag.data.transforms import geometric_adstock, hill, media_response


def test_adstock_zero_theta_is_identity():
    x = np.array([1.0, 0.0, 3.0, 2.0])
    assert np.allclose(geometric_adstock(x, 0.0), x)


def test_adstock_impulse_decays_geometrically():
    x = np.array([10.0, 0, 0, 0])
    assert np.allclose(geometric_adstock(x, 0.5), [10, 5, 2.5, 1.25])


def test_adstock_rejects_invalid_theta():
    with pytest.raises(ValueError):
        geometric_adstock(np.ones(3), 1.0)


def test_hill_is_half_at_k():
    assert hill(np.array([4.0]), k=4.0, shape=2.0)[0] == pytest.approx(0.5)


def test_hill_is_monotonic_and_bounded():
    y = hill(np.linspace(0, 100, 50), k=5.0, shape=1.5)
    assert np.all(np.diff(y) >= 0)
    assert y[0] == 0 and y[-1] < 1


def test_media_response_scales_with_beta():
    x = np.array([1.0, 2.0, 3.0])
    a = media_response(x, beta=1.0, theta=0.3, k=2.0, shape=1.0)
    b = media_response(x, beta=3.0, theta=0.3, k=2.0, shape=1.0)
    assert np.allclose(b, 3 * a)
