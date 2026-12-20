from cache import LruCache

_cache = LruCache()


def get_widget(widget_id, loader):
    cached = _cache.get(widget_id)
    if cached is not None:
        return cached
    widget = loader(widget_id)
    _cache.set(widget_id, widget)
    return widget
