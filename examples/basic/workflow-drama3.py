from ssui import SSUIConfig, Voice, workflow
from ssui_voice.Drama3 import GenDrama3

config = SSUIConfig()


@workflow
def drama3(text: str) -> Voice:
    return GenDrama3(config("Drama 3"), text)


@workflow
def warmup_drama3() -> str:
    options = config("Drama 3")
    GenDrama3(options, "", warmup_only=True)
    return "Drama 3 ready"
