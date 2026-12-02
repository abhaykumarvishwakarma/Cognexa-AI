from functools import lru_cache

import tiktoken


@lru_cache(maxsize=1)
def get_tokenizer(name: str = "cl100k_base") -> tiktoken.Encoding:
    """Load and cache a tokenizer only when tokenization is required."""
    return tiktoken.get_encoding(name)