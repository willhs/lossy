"""The few google.genai types the encoder builds. Fake: plain holders."""
from types import SimpleNamespace


class _Holder(SimpleNamespace):
    def __init__(self, **kw):
        super().__init__(**kw)


class Content(_Holder):
    pass


class GenerateContentConfig(_Holder):
    pass


class HttpOptions(_Holder):
    pass


class Part(_Holder):
    @classmethod
    def from_text(cls, *, text):
        return cls(text=text, inline_data=None)

    @classmethod
    def from_bytes(cls, *, data, mime_type):
        return cls(text=None, inline_data=SimpleNamespace(data=data, mime_type=mime_type))
