import json
import sqlite3
import struct
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

from recipe_rag.config import DIMENSIONS
from recipe_rag.embeddings import Embeddings, text_hash
from recipe_rag.index import build_index, index_record
from recipe_rag.prepare import FoodDictionary
from recipe_rag.public_vectors import PublicVectors, export_public_vectors


class PortableVectorTests(unittest.TestCase):
    def test_export_only_public_recipe_documents_and_offline_import(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            path, bundle, cache = root / 'recipes.jsonl', root / 'public.sqlite3', root / 'cache.sqlite3'
            food = FoodDictionary()
            recipe = {'id': 'mfds_1', 'source': 'mfds', 'title': '테스트 두부', 'embed_text': '테스트 레시피',
                      'ingredients': [{'name': '두부', 'food_id': food.resolve('두부')}]}
            path.write_text(json.dumps(recipe, ensure_ascii=False) + '\n', encoding='utf-8')
            digest = index_record(recipe, food)[1]['text_hash']
            private = text_hash('사용자 개인 검색어')
            blob = struct.pack(f'<{DIMENSIONS}f', *([0.125] * DIMENSIONS))
            Embeddings(cache)
            with closing(sqlite3.connect(cache)) as conn:
                conn.executemany('INSERT INTO vectors VALUES (?, ?)', [(digest, blob), (private, blob)])
                conn.commit()
            export_public_vectors(path, bundle, cache)
            with PublicVectors(bundle) as public:
                self.assertEqual(public.vector('mfds_1', digest), [0.125] * DIMENSIONS)
                self.assertIsNone(public.vector('mfds_1', private))
                self.assertEqual(public.conn.execute('SELECT COUNT(*) FROM documents').fetchone()[0], 1)

            # A fresh machine has an empty local embedding cache and an empty index.
            class Collection:
                def __init__(self):
                    self.rows = {'user_1': {'source': 'user'}}

                def get(self, include):
                    return {'ids': list(self.rows), 'metadatas': list(self.rows.values())}

                def upsert(self, ids, documents, metadatas, embeddings):
                    self.rows.update(zip(ids, metadatas))

                def delete(self, ids):
                    for rid in ids:
                        del self.rows[rid]

                def count(self):
                    return len(self.rows)

            collection = Collection()
            with patch('recipe_rag.index.get_collection', return_value=collection), \
                    patch.object(Embeddings, '_request', side_effect=AssertionError('No API calls for public startup')):
                for _ in range(2):
                    self.assertIs(build_index(path, index_path=root / 'index', bundle_path=bundle,
                                              cache_path=root / 'fresh-cache.sqlite3', allow_api=False,
                                              verbose=False), collection)
                    self.assertEqual(set(collection.rows), {'mfds_1', 'user_1'})

    def test_unseen_query_calls_api_only_once(self):
        with tempfile.TemporaryDirectory() as directory:
            embeddings = Embeddings(Path(directory) / 'cache.sqlite3')
            query = '새로운 자연어 검색어'
            with patch.object(embeddings, '_request', return_value=[[0.125] * DIMENSIONS]) as request:
                with self.assertRaises(RuntimeError):
                    embeddings.embed([query], allow_api=False)
                self.assertEqual(request.call_count, 0)
                embeddings.embed([query])
                embeddings.embed([query])
                request.assert_called_once_with([query])
                self.assertEqual(embeddings.api_vectors, 1)


if __name__ == '__main__':
    unittest.main()
