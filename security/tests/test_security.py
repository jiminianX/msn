import security.security as sec


def test_read():
    recs = sec.read()
    assert isinstance(recs, dict)
    for feature in recs:
        assert isinstance(feature, str)
        assert len(feature) > 0


def test_read_feature_returns_a_feature_s_record(monkeypatch):
    monkeypatch.setattr(sec, 'security_recs', None)
    assert sec.read_feature(sec.PEOPLE) == sec.temp_recs[sec.PEOPLE]


def test_read_feature_returns_none_for_an_unknown_feature(monkeypatch):
    monkeypatch.setattr(sec, 'security_recs', None)
    assert sec.read_feature('no such feature') is None


def test_needs_recs_loads_the_records_only_when_missing(monkeypatch):
    loads = []
    monkeypatch.setattr(sec, 'security_recs', None)
    monkeypatch.setattr(sec, 'read',
                        lambda: loads.append(1) or {'f': {}})

    @sec.needs_recs
    def features():
        return sec.security_recs

    assert features() == {'f': {}}
    assert features() == {'f': {}}
    assert len(loads) == 1


def test_needs_recs_keeps_the_wrapped_function_s_name():
    @sec.needs_recs
    def some_check():
        """Docs."""

    assert some_check.__name__ == 'some_check'
    assert some_check.__doc__ == 'Docs.'
