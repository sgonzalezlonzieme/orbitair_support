from contextlib import nullcontext
from dataclasses import replace
import unittest
from unittest.mock import Mock

from clients.embeddings import EMBEDDING_MODEL, EMBEDDING_PROVIDER, EMBEDDING_REVISION
from clients.supabase.corpus_index import Chunk, sync_chunks
from entities.chunking import STRUCTURE, TOKEN_WINDOW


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
            chunk.index, chunk.section, STRUCTURE,
            EMBEDDING_PROVIDER, EMBEDDING_MODEL, EMBEDDING_REVISION, True,
        )

    def test_changed_chunk_retires_old_metadata_and_inserts_a_new_version(self):
        self.conn.execute.return_value.fetchall.return_value = [self.row()]
        changed = replace(self.chunk, text="Texto vigente")
        embed = Mock(return_value=[[0.25] * 384])

        self.assertEqual(sync_chunks(self.conn, [changed], embed), (1, 1))
        embed.assert_called_once_with([changed.text])
        queries = [" ".join(call.args[0].split()) for call in self.conn.execute.call_args_list]
        self.assertIn("update public.metadata_e5 set active = false where id = any(%s)", queries)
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


    def test_window_index_reads_only_its_strategy(self):
        chunk = replace(self.chunk, id="DOC::token_window::000")
        self.conn.execute.return_value.fetchall.return_value = []
        embed = Mock(return_value=[[0.25] * 384])

        self.assertEqual(sync_chunks(self.conn, [chunk], embed, strategy=TOKEN_WINDOW), (1, 0))
        query, params = self.conn.execute.call_args_list[1].args
        self.assertIn("m.chunking_strategy = %s", query)
        self.assertEqual(params, (TOKEN_WINDOW, [chunk.document_id], [chunk.id]))
        self.assertEqual(self.conn.execute.call_args_list[2].args[1][3], TOKEN_WINDOW)
