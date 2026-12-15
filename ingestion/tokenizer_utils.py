
from functools import lru_cache
from transformers import AutoTokenizer

from config import (
    EMBEDDING_MODEL,
    TOKENIZER_REVISION,
    MODEL_MAX_TOKENS,
    CHUNK_MAX_TOKENS,
    PASSAGE_PREFIX,
    TOKENIZER_LOCAL_ONLY
)


@lru_cache(maxsize=1)
def get_tokenizer():

    return AutoTokenizer.from_pretrained(
        EMBEDDING_MODEL,
        revision=TOKENIZER_REVISION,
        use_fast=True,
        local_files_only=TOKENIZER_LOCAL_ONLY
    )


def count_tokens(text, add_special_tokens=False):

    tokenizer = get_tokenizer()

    token_ids = tokenizer.encode(
        text,
        add_special_tokens=add_special_tokens,
        truncation=False,
        verbose=False
    )

    return len(token_ids)


def count_passage_tokens(text):

    return count_tokens(
        PASSAGE_PREFIX + text,
        add_special_tokens=True
    )


def fits_chunk_budget(text):

    return (
        count_passage_tokens(text)
        <= CHUNK_MAX_TOKENS
    )


def fits_model_limit(text):

    return (
        count_passage_tokens(text)
        <= MODEL_MAX_TOKENS
    )
