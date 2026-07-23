from .openai_compatible import OpenAICompatibleClient


def build_llm_client(config):
    return OpenAICompatibleClient(config)


__all__ = ["OpenAICompatibleClient", "build_llm_client"]
