from contextlib import nullcontext
from dataclasses import replace
import unittest
from unittest.mock import Mock

from clients.supabase.corpus_index import CHUNKING_STRATEGY, Chunk, sync_chunks


class CorpusIndexTests(unittest.TestCase):
    def setUp(self):
        self.chunk = Chunk("DOC::1", "DOC", 0, "1", "Texto inicial")
        self.conn = Mock()
        self.conn.transaction.return_value = nullcontext()
        self.conn.execute.return_value.fetchone.return_value = ("new-metadata",)

    def row(self):
        chunk = self.chunk
        return (
            chunk.id, chunk.text, "old-metadata", chunk.document_id,
            chunk.index, chunk.section, CHUNKING_STRATEGY,
            "openai", "text-embedding-3-small", None, True,
        )

    def test_changed_chunk_retires_old_metadata_and_inserts_a_new_version(self):
        self.conn.execute.return_value.fetchall.return_value = [self.row()]
        changed = replace(self.chunk, text="Texto vigente")
        embed = Mock(return_value=[[0.25] * 1536])

        self.assertEqual(sync_chunks(self.conn, [changed], embed), (1, 1))
        embed.assert_called_once_with([changed.text])
        queries = [" ".join(call.args[0].split()) for call in self.conn.execute.call_args_list]
        self.assertIn("update public.metadata set active = false where id = any(%s)", queries)
        self.assertFalse(any(query.startswith("delete") for query in queries))
        self.assertEqual(
            self.conn.execute.call_args.args[1][::2],
            (changed.id, changed.text),
        )
        self.assertEqual(self.conn.execute.call_args.args[1][-1], "new-metadata")

    def test_unchanged_active_chunk_is_reused(self):
        self.conn.execute.return_value.fetchall.return_value = [self.row()]
        embed = Mock()
        self.assertEqual(sync_chunks(self.conn, [self.chunk], embed), (0, 0))
        embed.assert_not_called()
        self.assertEqual(self.conn.execute.call_count, 2)
