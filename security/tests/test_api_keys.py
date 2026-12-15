import pytest

import security.api_keys as ak

JOSEPH_KEY = 'joseph-test-key'
TA_KEY = 'ta-test-key'


@pytest.fixture
def two_keys(monkeypatch):
    monkeypatch.setenv(ak.API_KEYS_VAR,
                       f'joseph:{JOSEPH_KEY}, ta:{TA_KEY}')


def test_each_key_maps_to_its_owner(two_keys):
    assert ak.key_owner(JOSEPH_KEY) == 'joseph'
    assert ak.key_owner(TA_KEY) == 'ta'


@pytest.mark.parametrize('bad_key', [
    None, '', 'wrong', JOSEPH_KEY.upper(), JOSEPH_KEY[:-1],
    f'joseph:{JOSEPH_KEY}', 'clé-ключ',
])
def test_unknown_key_has_no_owner(two_keys, bad_key):
    assert ak.key_owner(bad_key) is None


def test_removing_an_entry_revokes_only_that_key(two_keys, monkeypatch):
    monkeypatch.setenv(ak.API_KEYS_VAR, f'joseph:{JOSEPH_KEY}')
    assert ak.key_owner(TA_KEY) is None
    assert ak.key_owner(JOSEPH_KEY) == 'joseph'


@pytest.mark.parametrize('value', [None, '', '   ', ',', ' , '])
def test_no_keys_is_an_error_rather_than_open_access(monkeypatch, value):
    if value is None:
        monkeypatch.delenv(ak.API_KEYS_VAR, raising=False)
    else:
        monkeypatch.setenv(ak.API_KEYS_VAR, value)
    with pytest.raises(ak.KeysNotConfigured):
        ak.key_owner('anything')


@pytest.mark.parametrize('entry', ['sekret', 'ta:', ':sekret', 'ta: '])
def test_malformed_entry_is_an_error_that_hides_the_key(monkeypatch, entry):
    monkeypatch.setenv(ak.API_KEYS_VAR, f'joseph:{JOSEPH_KEY},{entry}')
    with pytest.raises(ak.KeysNotConfigured) as err:
        ak.key_owner(JOSEPH_KEY)
    assert 'sekret' not in str(err.value)
    assert JOSEPH_KEY not in str(err.value)


def test_duplicate_name_is_an_error(monkeypatch):
    monkeypatch.setenv(ak.API_KEYS_VAR, 'ta:one,ta:two')
    with pytest.raises(ak.KeysNotConfigured):
        ak.key_owner('one')


def test_generated_keys_are_unique_and_load_back(monkeypatch):
    names = ('joseph', 'jason', 'ta')
    keys = ak.generate_keys(names)
    assert tuple(keys) == names
    assert len(set(keys.values())) == len(names)
    monkeypatch.setenv(ak.API_KEYS_VAR, ak.format_keys(keys))
    for name, key in keys.items():
        assert ak.key_owner(key) == name


@pytest.mark.parametrize('names', [
    [], ['a:b'], ['a,b'], [' '], ["o'brien"], ['ta', 'ta'],
])
def test_generate_keys_rejects_unusable_names(names):
    with pytest.raises(ValueError):
        ak.generate_keys(names)


def test_main_prints_the_wsgi_line_and_each_key(capsys):
    assert ak.main(['joseph', 'ta']) == 0
    out = capsys.readouterr().out
    assert f"os.environ['{ak.API_KEYS_VAR}'] = 'joseph:" in out
    assert 'ta:' in out


def test_main_reports_bad_names(capsys):
    assert ak.main([]) == 1
    assert capsys.readouterr().err


def test_load_keys_returns_each_name_and_key(two_keys):
    assert ak.load_keys() == {'joseph': JOSEPH_KEY, 'ta': TA_KEY}


def test_load_keys_ignores_blank_entries_and_spaces(monkeypatch):
    monkeypatch.setenv(ak.API_KEYS_VAR, ' , joseph : abc ,, ')
    assert ak.load_keys() == {'joseph': 'abc'}


def test_load_keys_keeps_a_colon_inside_a_key(monkeypatch):
    monkeypatch.setenv(ak.API_KEYS_VAR, 'joseph:a:b')
    assert ak.load_keys() == {'joseph': 'a:b'}


def test_load_keys_names_the_bad_entry_by_position(monkeypatch):
    monkeypatch.setenv(ak.API_KEYS_VAR, 'joseph:abc,ta:')
    with pytest.raises(ak.KeysNotConfigured, match='Entry 2'):
        ak.load_keys()
