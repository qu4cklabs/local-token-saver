import tempfile
import unittest
from pathlib import Path

from local_token_saver.apply_blocks import apply_blocks
from local_token_saver.indexer import sync_index
from local_token_saver.retriever import search_repo
from local_token_saver.router import candidate_urls


class TestTokenSaver(unittest.TestCase):
    def test_apply_blocks_exact_and_reindent_fallback(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            target = root / "sample.py"
            target.write_text("def outer():\n    x = 1\n    return x\n", encoding="utf-8")

            # Indentation-drifted SEARCH block should still match and preserve 4-space indent
            patch = (
                "FILE: sample.py\n"
                "<<<<<<< SEARCH\n"
                "x = 1\n"
                "return x\n"
                "=======\n"
                "x = 42\n"
                "return x\n"
                ">>>>>>> REPLACE\n"
            )
            self.assertTrue(apply_blocks(patch, base_dir=root))
            self.assertEqual(target.read_text(encoding="utf-8"), "def outer():\n    x = 42\n    return x\n")

    def test_hybrid_index_and_search(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "router_demo.py").write_text(
                "def calculate_token_savings(cloud_tokens: int, local_tokens: int) -> float:\n"
                "    '''Return percentage of tokens saved by local offload.'''\n"
                "    return local_tokens / max(1, cloud_tokens + local_tokens)\n",
                encoding="utf-8",
            )
            updated = sync_index(root, embed=False)
            self.assertEqual(updated, 1)
            ms, hits = search_repo(root, "calculate_token_savings", top_k=3, use_semantic=False)
            self.assertGreaterEqual(len(hits), 1)
            self.assertEqual(hits[0].path, "router_demo.py")
            self.assertIn("func calculate_token_savings", hits[0].symbols)

    def test_router_candidates_non_empty(self):
        self.assertTrue(len(candidate_urls("fast")) >= 1)
        self.assertTrue(len(candidate_urls("heavy")) >= 1)


if __name__ == "__main__":
    unittest.main()
