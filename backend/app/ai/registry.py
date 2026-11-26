import functools
import logging

from app.ai.base import AIProvider
from app.ai.mock_provider import MockRuleProvider
from app.core.config import get_settings

log = logging.getLogger("autodiag.ai")


@functools.lru_cache(maxsize=1)
def _ml() -> AIProvider | None:
    try:
        from app.ai.ml_provider import MLProvider
        return MLProvider()
    except Exception as e:  # missing model file, scikit-learn/joblib not installed, feature skew ...
        log.error("AI_PROVIDER=ml but the model cannot be loaded (%s): falling back to the DEMO rule provider", e)
        return None


def get_ai_provider() -> AIProvider:
    """AI_PROVIDER=mock (rules, default) | ml (simulation-trained model + rules; falls back to rules, visibly, if it cannot load)."""
    name = get_settings().ai_provider.lower()
    if name == "mock":
        return MockRuleProvider()
    if name == "ml":
        return _ml() or MockRuleProvider()      # /api/health reports the provider actually in use
    raise RuntimeError(f"Unknown AI_PROVIDER '{name}'. Use 'mock' or 'ml'.")
