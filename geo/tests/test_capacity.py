"""
Tests for venue capacity rankings.
"""

import pytest

from geo.capacity import rank_venues_by_capacity


@pytest.fixture
def sample_venues():
    return [
        {
            'name': 'Arena A',
            'state_code': 'NY',
            'capacity': '19000',
        },
        {
            'name': 'Stadium B',
            'state_code': 'CA',
            'capacity': '25000',
        },
        {
            'name': 'Arena C',
            'state_code': 'NY',
            'capacity': '21000',
        },
    ]


def test_rank_by_capacity(sample_venues):
    result = rank_venues_by_capacity(sample_venues)

    assert [v['name'] for v in result] == [
        'Stadium B', 'Arena C', 'Arena A'
    ]


def test_filter_by_state(sample_venues):
    result = rank_venues_by_capacity(sample_venues, 'NY')

    assert [v['name'] for v in result] == [
        'Arena C', 'Arena A'
    ]


def test_case_insensitive_state_filter(sample_venues):
    result = rank_venues_by_capacity(sample_venues, 'ny')
    assert len(result) == 2


def test_empty_venues():
    assert rank_venues_by_capacity([]) == []


def test_no_matching_state(sample_venues):
    assert rank_venues_by_capacity(sample_venues, 'FL') == []


def test_invalid_capacity():
    venues = [{'name': 'Bad Arena', 'capacity': 'unknown'}]

    with pytest.raises(ValueError):
        rank_venues_by_capacity(venues)


def test_negative_capacity():
    venues = [{'name': 'Bad Arena', 'capacity': -100}]

    with pytest.raises(ValueError):
        rank_venues_by_capacity(venues)


def test_original_data_unchanged(sample_venues):
    original_order = [v['name'] for v in sample_venues]

    rank_venues_by_capacity(sample_venues)

    assert [v['name'] for v in sample_venues] == original_order


def test_filter_by_country():
    venues = [
        {'name': 'US Arena', 'country_code': 'US',
         'capacity': 20000},
        {'name': 'Canada Arena', 'country_code': 'CA',
         'capacity': 19000},
    ]

    result = rank_venues_by_capacity(venues, country_code='CA')

    assert [v['name'] for v in result] == ['Canada Arena']


def test_country_filter_case_insensitive():
    venues = [
        {'name': 'Canada Arena', 'country_code': 'CA',
         'capacity': 19000},
    ]

    result = rank_venues_by_capacity(venues, country_code='ca')

    assert len(result) == 1


def test_invalid_country_filter():
    with pytest.raises(ValueError):
        rank_venues_by_capacity([], country_code=123)


def test_capacity_top_two(sample_venues):
    result = rank_venues_by_capacity(sample_venues, limit=2)

    assert [v['name'] for v in result] == [
        'Stadium B', 'Arena C'
    ]


def test_capacity_limit_with_state(sample_venues):
    result = rank_venues_by_capacity(
        sample_venues, state_code='NY', limit=1
    )

    assert [v['name'] for v in result] == ['Arena C']


@pytest.mark.parametrize('invalid_limit', [0, -1, 1.5, True])
def test_invalid_capacity_limit(invalid_limit):
    with pytest.raises(ValueError):
        rank_venues_by_capacity([], limit=invalid_limit)


@pytest.mark.parametrize('kwargs', [
    {'state_code': 36}, {'country_code': ['US']},
])
def test_filter_codes_must_be_text(sample_venues, kwargs):
    with pytest.raises(ValueError):
        rank_venues_by_capacity(sample_venues, **kwargs)


def test_every_venue_must_be_a_dictionary():
    with pytest.raises(ValueError, match='dictionary'):
        rank_venues_by_capacity(['Arena A'])


@pytest.mark.parametrize('field,kwargs', [
    ('state_code', {'state_code': 'NY'}),
    ('country_code', {'country_code': 'US'}),
])
def test_a_venue_code_that_is_not_text_is_rejected(field, kwargs):
    venues = [{'capacity': 100, field: None}]
    with pytest.raises(ValueError, match='Invalid'):
        rank_venues_by_capacity(venues, **kwargs)


@pytest.mark.parametrize('capacity', [True, 1000.5])
def test_capacity_must_be_a_whole_number_not_a_bool(capacity):
    with pytest.raises(ValueError):
        rank_venues_by_capacity([{'capacity': capacity}])


def test_a_whole_float_capacity_is_accepted():
    ranked = rank_venues_by_capacity([{'capacity': 1000.0}])
    assert ranked == [{'capacity': 1000.0}]
