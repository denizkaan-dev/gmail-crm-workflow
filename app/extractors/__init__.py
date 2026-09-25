from .base import ExtractionError, Extractor, TransientError

__all__ = ["Extractor", "ExtractionError", "TransientError", "build_extractor"]


def build_extractor(kind: str):
    if kind == "rules":
        from .rules import RuleExtractor
        return RuleExtractor()
    if kind == "anthropic":
        from .llm import AnthropicExtractor
        return AnthropicExtractor()
    if kind == "openai":
        from .llm import OpenAIExtractor
        return OpenAIExtractor()
    raise ValueError(f"Unknown extractor: {kind}")
