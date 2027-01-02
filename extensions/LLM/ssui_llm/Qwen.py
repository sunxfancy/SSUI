"""Workflow adapter for llm.Qwen."""
from ssui.backend_adapter import initialize_adapter
from ssui.annotation import param
from ssui.controller import Random, Slider

_delegate = initialize_adapter(globals(), "llm.Qwen")

Chat = _delegate("Chat")
Chat = param("top_p", Slider(0.0, 1.0, 0.1), default=0.9)(Chat)
Chat = param("max_length", Slider(100, 2048, 100), default=2048)(Chat)
Chat = param("temperature", Slider(0.0, 2.0, 0.1), default=0.7)(Chat)
