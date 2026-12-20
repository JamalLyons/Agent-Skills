"""In-process LRU cache. Process-local; not shared across workers."""
from collections import OrderedDict


class LruCache:
    def __init__(self, max_items=128):
        self.max_items = max_items
        self._data = OrderedDict()

    def get(self, key):
        if key not in self._data:
            return None
        self._data.move_to_end(key)
        return self._data[key]

    def set(self, key, value):
        self._data[key] = value
        self._data.move_to_end(key)
        while len(self._data) > self.max_items:
            self._data.popitem(last=False)
