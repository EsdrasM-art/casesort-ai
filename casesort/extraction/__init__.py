"""GenAI Extraction Service: turns document text into candidate facts and dates."""

from .base import Candidate, check_candidates
from .offline import OfflineExtractor
from .claude import ClaudeExtractor


def get_extractor(settings):
    """Pick the extractor from settings. Offline is the default so the
    prototype runs with no API key."""
    if settings.extractor == "claude":
        if not settings.anthropic_api_key:
            raise RuntimeError("CASESORT_EXTRACTOR=claude needs ANTHROPIC_API_KEY")
        return ClaudeExtractor(settings.anthropic_api_key, settings.anthropic_model,
                               fallback=OfflineExtractor())
    return OfflineExtractor()


__all__ = ["Candidate", "check_candidates", "OfflineExtractor", "ClaudeExtractor",
           "get_extractor"]
