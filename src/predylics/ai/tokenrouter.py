"""TokenRouter product extraction adapter."""

from predylics.ai.chat import ChatCompletions

ENDPOINT = "https://api.tokenrouter.com/v1/chat/completions"
DEFAULT_MODEL = "deepseek/deepseek-v4.1-flash-1214-free"


class TokenRouter(ChatCompletions):
    endpoint = ENDPOINT
    default_model = DEFAULT_MODEL
    provider_name = "TokenRouter"
    env_prefix = "TOKENROUTER"
