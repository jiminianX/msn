import pytest

import data.cache as cache

NAME = 'things'
OTHER = 'other things'


class Loader:
    """A stand-in for a database read that counts its calls."""
    def __init__(self, value):
        self.value = value
        self.calls = 0

    def __call__(self):
        self.calls += 1
        return self.value


class Clock:
    """A clock that only moves when a test moves it."""
    def __init__(self):
        self.now = 1000.0

    def __call__(self):
        return self.now


@pytest.fixture
def clock(monkeypatch):
    fake = Clock()
    monkeypatch.setattr(cache, 'clock', fake)
    return fake


def failing():
    raise RuntimeError('database is down')


def test_first_read_calls_the_loader(clock):
    load = Loader({'a': 1})
    assert cache.get_or_load(NAME, load) == {'a': 1}
    assert load.calls == 1


def test_second_read_within_the_ttl_does_not(clock):
    load = Loader({'a': 1})
    cache.get_or_load(NAME, load)
    clock.now += cache.TTL_SECONDS - 1
    assert cache.get_or_load(NAME, load) == {'a': 1}
    assert load.calls == 1


def test_a_read_after_the_ttl_loads_again(clock):
    load = Loader({'a': 1})
    cache.get_or_load(NAME, load)
    clock.now += cache.TTL_SECONDS
    cache.get_or_load(NAME, load)
    assert load.calls == 2


def test_the_ttl_can_be_set_per_call(clock):
    load = Loader({'a': 1})
    cache.get_or_load(NAME, load, ttl=5)
    clock.now += 5
    cache.get_or_load(NAME, load, ttl=5)
    assert load.calls == 2


def test_names_are_cached_separately(clock):
    first, second = Loader({'a': 1}), Loader({'b': 2})
    assert cache.get_or_load(NAME, first) == {'a': 1}
    assert cache.get_or_load(OTHER, second) == {'b': 2}
    assert (first.calls, second.calls) == (1, 1)


def test_invalidate_makes_the_next_read_load_again(clock):
    load = Loader({'a': 1})
    cache.get_or_load(NAME, load)
    cache.invalidate(NAME)
    cache.get_or_load(NAME, load)
    assert load.calls == 2


def test_invalidate_leaves_other_names_cached(clock):
    load, other = Loader({'a': 1}), Loader({'b': 2})
    cache.get_or_load(NAME, load)
    cache.get_or_load(OTHER, other)
    cache.invalidate(NAME)
    cache.get_or_load(OTHER, other)
    assert other.calls == 1


def test_invalidate_an_uncached_name_is_harmless():
    cache.invalidate('never cached')


def test_clear_empties_the_cache(clock):
    load, other = Loader({'a': 1}), Loader({'b': 2})
    cache.get_or_load(NAME, load)
    cache.get_or_load(OTHER, other)
    cache.clear()
    cache.get_or_load(NAME, load)
    cache.get_or_load(OTHER, other)
    assert (load.calls, other.calls) == (2, 2)


def test_changing_a_result_does_not_change_the_cache(clock):
    load = Loader({'a': {'n': 1}})
    first = cache.get_or_load(NAME, load)
    first['a']['n'] = 99
    second = cache.get_or_load(NAME, load)
    second['b'] = 2
    assert cache.get_or_load(NAME, load) == {'a': {'n': 1}}


def test_changing_the_loaded_value_does_not_change_the_cache(clock):
    load = Loader({'a': {'n': 1}})
    cache.get_or_load(NAME, load)
    load.value['a']['n'] = 99
    assert cache.get_or_load(NAME, load) == {'a': {'n': 1}}


def test_errors_are_not_cached(clock):
    with pytest.raises(RuntimeError):
        cache.get_or_load(NAME, failing)
    load = Loader({'a': 1})
    assert cache.get_or_load(NAME, load) == {'a': 1}
    assert load.calls == 1


def test_an_expired_entry_is_not_served_when_the_reload_fails(clock):
    cache.get_or_load(NAME, Loader({'a': 1}))
    clock.now += cache.TTL_SECONDS
    with pytest.raises(RuntimeError):
        cache.get_or_load(NAME, failing)


def test_a_load_overtaken_by_an_invalidate_is_not_stored(clock):
    """
    A write that lands while a read is under way must not be hidden by
    the older data that read returns.
    """
    def load_then_a_write_lands():
        cache.invalidate(NAME)
        return {'a': 'old'}

    assert cache.get_or_load(NAME, load_then_a_write_lands) == {'a': 'old'}
    load = Loader({'a': 'new'})
    assert cache.get_or_load(NAME, load) == {'a': 'new'}
    assert load.calls == 1
