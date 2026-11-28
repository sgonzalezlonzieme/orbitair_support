from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

import numpy as np

from clients import embeddings


class E5EmbeddingTests(unittest.TestCase):
    def test_prefixes_padding_and_normalized_pooling(self):
        tokenizer = Mock()
        tokenizer.encode_batch.side_effect = [
            [SimpleNamespace(ids=[0, 5, 2]), SimpleNamespace(ids=[0, 6, 7, 2])],
            [SimpleNamespace(ids=[0, 8, 2])],
        ]
        tokenizer.token_to_id.return_value = 1
        session = Mock()
        session.get_inputs.return_value = [
            SimpleNamespace(name="input_ids"), SimpleNamespace(name="attention_mask"),
        ]
        passages = np.zeros((2, 4, embeddings.EMBEDDING_DIMENSIONS), dtype=np.float32)
        passages[:, :, 0] = 1
        passages[0, 3, 1] = 100
        session.run.side_effect = [[passages], [passages[:1, :3, :]]]
        with patch.object(embeddings, "_tokenizer", return_value=tokenizer), patch.object(
            embeddings, "_session", return_value=session
        ):
            passage_vectors = embeddings.embed_passages(["Primero", "Segundo"])
            query_vector = embeddings.embed_query("¿Cuál?")

        self.assertEqual(tokenizer.encode_batch.call_args_list[0].args[0], ["passage: Primero", "passage: Segundo"])
        tokenizer.encode_batch.assert_called_with(["query: ¿Cuál?"])
        sent = session.run.call_args_list[0].args[1]
        np.testing.assert_array_equal(sent["input_ids"][0], [0, 5, 2, 1])
        np.testing.assert_array_equal(sent["attention_mask"][0], [1, 1, 1, 0])
        np.testing.assert_allclose(passage_vectors, [query_vector, query_vector])
        self.assertAlmostEqual(np.linalg.norm(query_vector), 1)

    def test_long_passages_are_rejected_before_inference(self):
        tokenizer = Mock()
        tokenizer.encode_batch.return_value = [SimpleNamespace(ids=[1] * (embeddings.MAX_TOKENS + 1))]
        with patch.object(embeddings, "_tokenizer", return_value=tokenizer), patch.object(
            embeddings, "_session"
        ) as session:
            with self.assertRaisesRegex(ValueError, "512 tokens"):
                embeddings.embed_passages(["Texto largo"])
            session.assert_not_called()
