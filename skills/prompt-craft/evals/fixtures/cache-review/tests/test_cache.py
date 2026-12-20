import unittest

from src.cache import LruCache


class CacheTests(unittest.TestCase):
    def test_evicts_oldest(self):
        cache = LruCache(max_items=1)
        cache.set("a", 1)
        cache.set("b", 2)
        self.assertIsNone(cache.get("a"))
        self.assertEqual(cache.get("b"), 2)


if __name__ == "__main__":
    unittest.main()
