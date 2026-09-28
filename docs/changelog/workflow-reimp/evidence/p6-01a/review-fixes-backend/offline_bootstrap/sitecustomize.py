"""Prevent import-time tiktoken data downloads during offline unit verification."""

import tiktoken

class _OfflineEncoding:
    def encode(self, text, *args, **kwargs):
        return list(str(text).encode("utf-8"))

_encoding = _OfflineEncoding()
tiktoken.encoding_for_model = lambda model: _encoding
tiktoken.get_encoding = lambda name: _encoding
