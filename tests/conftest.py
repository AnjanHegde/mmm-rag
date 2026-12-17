"""Shared test setup.

The suite checks Brewbloom's data, documents and answers, so it selects that brand the same way a user does:
through MMM_BRAND. Tests of brand selection itself set or clear the variable with monkeypatch.
"""

import os

from mmm_rag.brand import BRAND_ENV

os.environ[BRAND_ENV] = "brewbloom"
