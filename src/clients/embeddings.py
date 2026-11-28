"""Local multilingual E5 embeddings using the published CPU ONNX model."""

from collections.abc import Sequence
from functools import lru_cache

EMBEDDING_PROVIDER = "local"
EMBEDDING_MODEL = "intfloat/multilingual-e5-small"
EMBEDDING_REVISION = "fd1525a9fd15316a2d503bf26ab031a61d056e98"
EMBEDDING_DIMENSIONS = 384
MAX_TOKENS = 512
BATCH_SIZE = 16


def _model_file(filename: str) -> str:
    from huggingface_hub import hf_hub_download

    return hf_hub_download(EMBEDDING_MODEL, filename, revision=EMBEDDING_REVISION, token=False)


@lru_cache(maxsize=1)
def _tokenizer():
    from tokenizers import Tokenizer

    return Tokenizer.from_file(_model_file("tokenizer.json"))


@lru_cache(maxsize=1)
def _session():
    from onnxruntime import InferenceSession

    return InferenceSession(_model_file("onnx/model.onnx"), providers=["CPUExecutionProvider"])


def token_offsets(text: str) -> list[tuple[int, int]]:
    encoding = _tokenizer().encode(text, add_special_tokens=False)
    return [offset for offset in encoding.offsets if offset[0] < offset[1]]


def passage_token_counts(texts: Sequence[str]) -> list[int]:
    return [len(item.ids) for item in _tokenizer().encode_batch([f"passage: {text}" for text in texts])]


def _embed(texts: Sequence[str], *, prefix: str) -> list[list[float]]:
    import numpy as np

    tokenizer = _tokenizer()
    vectors = []
    for start in range(0, len(texts), BATCH_SIZE):
        encoded = tokenizer.encode_batch([f"{prefix}: {text}" for text in texts[start:start + BATCH_SIZE]])
        lengths = [len(item.ids) for item in encoded]
        if prefix == "passage" and max(lengths) > MAX_TOKENS:
            raise ValueError("E5 passage exceeds 512 tokens.")
        width = min(max(lengths), MAX_TOKENS)
        input_ids = np.full((len(encoded), width), tokenizer.token_to_id("<pad>"), dtype=np.int64)
        attention_mask = np.zeros_like(input_ids)
        for index, item in enumerate(encoded):
            ids = item.ids
            if len(ids) > MAX_TOKENS:
                ids = [*ids[:MAX_TOKENS - 1], ids[-1]]
            input_ids[index, :len(ids)] = ids
            attention_mask[index, :len(ids)] = 1
        session = _session()
        inputs = {
            "input_ids": input_ids,
            "attention_mask": attention_mask,
            "token_type_ids": np.zeros_like(input_ids),
        }
        hidden, = session.run(["last_hidden_state"], {field.name: inputs[field.name] for field in session.get_inputs()})
        mask = attention_mask[..., None]
        pooled = (hidden * mask).sum(axis=1) / mask.sum(axis=1)
        norms = np.linalg.norm(pooled, axis=1, keepdims=True)
        if pooled.shape != (len(encoded), EMBEDDING_DIMENSIONS) or not np.isfinite(pooled).all() or (norms == 0).any():
            raise ValueError("Invalid E5 embedding.")
        vectors.extend((pooled / norms).tolist())
    return vectors


def embed_passages(texts: Sequence[str]) -> list[list[float]]:
    return _embed(texts, prefix="passage")


def embed_query(text: str) -> list[float]:
    return _embed([text], prefix="query")[0]
