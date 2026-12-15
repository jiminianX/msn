"""
Keep whole collections in RAM for a short time.

Every read endpoint used to ping MongoDB and then read a whole
collection, on every request. The collections are small and change
rarely, so data/load.py keeps each one here for TTL_SECONDS, and a
request within that time is answered without touching the database.

Limits, by design:
  * Each server process has its own cache. A venue write clears it in
    the process that made the write; another process can serve the old
    data until its copy expires, so for at most TTL_SECONDS.
  * Within TTL_SECONDS of a successful read, data is served even if
    MongoDB has since gone down. After that, reads fail with
    DatabaseDown as before.
  * A failed load is never stored, so an outage is not remembered.
  * A load that was under way when its name was invalidated is not
    stored either, since it may have read the data from before the
    write that caused the invalidation.
"""
import copy
import threading
import time

TTL_SECONDS = 60

# Seconds from an arbitrary start. Tests replace it to move time.
clock = time.monotonic

_entries = {}
# How many times each name has been invalidated. A load stores its
# result only if this has not changed while it ran.
_generations = {}
_lock = threading.Lock()


def get_or_load(name, load, ttl=TTL_SECONDS):
    """
    Return the value stored under `name`, or call `load()` to get it.

    A stored value is used until `ttl` seconds after it was loaded.
    Each caller gets its own deep copy, so changing a result can never
    change what the next caller gets. An exception from `load()` is
    passed on and nothing is stored.
    """
    with _lock:
        entry = _entries.get(name)
        generation = _generations.get(name, 0)
    if entry is not None and clock() < entry[0]:
        return copy.deepcopy(entry[1])
    value = load()
    with _lock:
        if _generations.get(name, 0) == generation:
            _entries[name] = (clock() + ttl, copy.deepcopy(value))
    return value


def invalidate(name):
    """Forget the value stored under `name`, so the next read loads it."""
    with _lock:
        _entries.pop(name, None)
        _generations[name] = _generations.get(name, 0) + 1


def clear():
    """Forget every stored value."""
    with _lock:
        _entries.clear()
