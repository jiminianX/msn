"""
Countries, states and cities: list, create, read, replace, change and
delete each one.

The three follow the same rules (see data/records.py), so one template
builds their routes, and their Swagger descriptions are written from
each collection's own fields and relationships. Reads are open; every
change needs an API key.
"""
from dataclasses import dataclass
from http import HTTPStatus

from flask import request
from flask_restx import Resource, fields

import werkzeug.exceptions as wz

import data.records as rec
import server.models as models
from server.common import (
    api, envelope, fails, needs_api_key, unavailable_when_db_is_down,
)

COUNTRIES_EP = '/countries'
COUNTRIES_RESP = 'Countries'
COUNTRY_RESP = 'Country'
STATES_EP = '/states'
STATES_RESP = 'States'
STATE_RESP = 'State'
CITIES_EP = '/cities'
CITIES_RESP = 'Cities'
CITY_RESP = 'City'

DB_DOWN = 'MongoDB is not reachable'


@dataclass(frozen=True)
class Filter:
    """A query parameter that keeps the records whose `field` matches:
    the whole value, or with `partial`, any part of it. Ignores case."""
    param: str
    field: str
    description: str
    partial: bool = False

    def keeps(self, record, wanted):
        have = str(record.get(self.field, '')).casefold()
        want = wanted.strip().casefold()
        return want in have if self.partial else have == want


@dataclass(frozen=True)
class Place:
    spec: rec.Spec
    path: str
    plural: str
    one: str
    filters: tuple = ()

    @property
    def deleted(self):
        return f'Deleted {self.spec.what}'

    @property
    def key_example(self):
        return next(f.example for f in self.spec.fields
                    if f.name == self.spec.key)


PLACES = (
    Place(rec.COUNTRY, COUNTRIES_EP, COUNTRIES_RESP, COUNTRY_RESP),
    Place(rec.STATE, STATES_EP, STATES_RESP, STATE_RESP, (
        Filter('country', 'country_code',
               'Optional country code, e.g. CA (case-insensitive)'),
    )),
    Place(rec.CITY, CITIES_EP, CITIES_RESP, CITY_RESP, (
        Filter('state', 'state_abbrev',
               'Optional state or province code, e.g. ON '
               '(case-insensitive)'),
        Filter('name', 'name',
               'Optional part of the city name, e.g. san '
               '(case-insensitive)', partial=True),
    )),
)


def call_store(place, action, *args):
    """Run a data/records.py write, turning its refusals into answers."""
    try:
        return action(place.spec, *args)
    except (rec.RecordExists, rec.RecordInUse) as err:
        raise wz.Conflict(str(err))
    except ValueError as err:
        raise wz.BadRequest(f'Invalid {place.spec.what}: {err}.')


def not_found(place, key):
    return wz.NotFound(f'No {place.spec.what} found with '
                       f'{place.spec.key} {key!r}.')


def documented(fn, summary, *paragraphs):
    """Give a handler its Swagger summary (one line, no full stop
    inside) and description."""
    fn.__doc__ = '\n\n'.join((summary,) + paragraphs)
    return fn


def rules_text(place):
    """What a write must satisfy, for the write descriptions."""
    spec = place.spec
    names = ', '.join(f'`{f.name}`' for f in spec.fields)
    lines = [f'Every field is required and no others are accepted: '
             f'{names}. Codes are stored upper-case.']
    lines += [f'`{p.field}` must name an existing {p.what}.'
              for p in spec.parents]
    return ' '.join(lines)


def in_use_text(place):
    """Who refers to records of this place, e.g. 'states or venues'."""
    return ' or '.join(d.what for d in place.spec.dependants)


def write_docs(fn, ok_status, ok_description, ok_doc, *errors):
    """Key check, database check, and the docs every write shares."""
    fn = needs_api_key(unavailable_when_db_is_down(fn))
    for status, description in errors + ((HTTPStatus.SERVICE_UNAVAILABLE,
                                          DB_DOWN),):
        fn = fails(status, description)(fn)
    return api.response(ok_status.value, ok_description, ok_doc)(fn)


def list_resource(place, model, list_doc, one_doc):
    """GET (list, with filters) and POST on /<places>."""
    spec, what = place.spec, place.spec.what

    def get(self):
        records = rec.load_all(spec)
        for filt in place.filters:
            wanted = request.args.get(filt.param)
            if wanted is not None:
                records = {key: record for key, record in records.items()
                           if filt.keeps(record, wanted)}
        return {place.plural: records}

    filter_text = (' Each filter keeps only the matches, filters combine, '
                   'and a filter that matches nothing returns an empty '
                   'result, not 404.' if place.filters else '')
    documented(get, f'Return every {what}, keyed on {spec.key}',
               f'Read from MongoDB through the RAM cache.{filter_text} '
               f'Returns 503 when MongoDB is not reachable.')
    get = unavailable_when_db_is_down(get)
    get = fails(HTTPStatus.SERVICE_UNAVAILABLE, DB_DOWN)(get)
    get = api.response(HTTPStatus.OK.value, 'Success', list_doc)(get)
    if place.filters:
        get = api.doc(params={f.param: f.description
                              for f in place.filters})(get)

    def post(self):
        record = call_store(place, rec.create, request.get_json(silent=True))
        location = f'{place.path}/{record[spec.key]}'
        return ({place.one: record}, HTTPStatus.CREATED,
                {'Location': location})

    documented(post, f'Create a {what}', rules_text(place),
               f'Returns 201 with the stored {what} and a `Location` '
               f'header, 400 for an invalid body, 409 when the '
               f'{spec.key} is taken, and 503 when MongoDB is not '
               f'reachable.')
    post = write_docs(post, HTTPStatus.CREATED, f'{place.one} created',
                      one_doc,
                      (HTTPStatus.BAD_REQUEST, f'Body is not a valid {what}'),
                      (HTTPStatus.CONFLICT,
                       f'A {what} with that {spec.key} already exists'))
    post = api.expect(model, validate=False)(post)
    return type(f'{place.one}Collection', (Resource,), {
        '__doc__': f'Every {what}.', 'get': get, 'post': post})


def item_resource(place, model, patch_model, one_doc, deleted_doc):
    """GET, PUT, PATCH and DELETE on /<places>/<key>."""
    spec, what = place.spec, place.spec.what
    in_use = in_use_text(place)
    in_use_error = (HTTPStatus.CONFLICT,
                    f'{in_use.capitalize()} refer to it by a field this '
                    f'changes')
    missing = (HTTPStatus.NOT_FOUND, f'{place.one} not found')

    def get(self, **path):
        record = rec.get_one(spec, path[spec.key])
        if record is None:
            raise not_found(place, path[spec.key])
        return {place.one: record}

    documented(get, f'Return one {what} by its {spec.key}',
               f'Lookup ignores case. Returns 404 for an unknown '
               f'{spec.key} and 503 when MongoDB is not reachable.')
    get = unavailable_when_db_is_down(get)
    get = fails(HTTPStatus.SERVICE_UNAVAILABLE, DB_DOWN)(get)
    get = fails(*missing)(get)
    get = api.response(HTTPStatus.OK.value, 'Success', one_doc)(get)

    def put(self, **path):
        record = call_store(place, rec.replace, path[spec.key],
                            request.get_json(silent=True))
        if record is None:
            raise not_found(place, path[spec.key])
        return {place.one: record}

    documented(put, f'Replace one {what}',
               rules_text(place) + f' The body\'s `{spec.key}` must match '
               f'the path. An unknown {spec.key} returns 404; use POST to '
               f'create.',
               f'Returns 409 if it would change a field that {in_use} '
               f'use to refer to this {what}.')
    put = write_docs(put, HTTPStatus.OK, f'{place.one} replaced', one_doc,
                     (HTTPStatus.BAD_REQUEST,
                      f'Body is not a valid {what}, or its {spec.key} '
                      f'does not match the path'),
                     missing, in_use_error)
    put = api.expect(model, validate=False)(put)

    def patch(self, **path):
        record = call_store(place, rec.patch, path[spec.key],
                            request.get_json(silent=True))
        if record is None:
            raise not_found(place, path[spec.key])
        return {place.one: record}

    documented(patch, f'Change some fields of one {what}',
               f'Send only the fields to change; the rest keep their '
               f'stored values. The result is checked by the same rules '
               f'as a create, and `{spec.key}` cannot change. An empty '
               f'patch is a 400.',
               f'Returns 409 if it would change a field that {in_use} '
               f'use to refer to this {what}.')
    patch = write_docs(patch, HTTPStatus.OK, f'{place.one} changed',
                       one_doc,
                       (HTTPStatus.BAD_REQUEST,
                        f'The patch is unusable, or the result would not '
                        f'be a valid {what}'),
                       missing, in_use_error)
    patch = api.expect(patch_model, validate=False)(patch)

    def delete(self, **path):
        if not call_store(place, rec.remove, path[spec.key]):
            raise not_found(place, path[spec.key])
        return {place.deleted: rec.normal_key(path[spec.key])}

    documented(delete, f'Delete one {what}',
               f'Lookup ignores case. A {what} cannot be deleted while '
               f'{in_use} still refer to it: that returns 409, so delete '
               f'or move them first.',
               f'Returns 200 with the {spec.key} that was deleted, and 404 '
               f'for an unknown one.')
    delete = write_docs(delete, HTTPStatus.OK, f'{place.one} deleted',
                        deleted_doc, missing,
                        (HTTPStatus.CONFLICT,
                         f'{in_use.capitalize()} still refer to it'))
    return type(f'{place.one}Item', (Resource,), {
        '__doc__': f'One {what}.', 'get': get, 'put': put,
        'patch': patch, 'delete': delete})


def add_routes(place):
    """Register the two routes, and their answer models, for a place."""
    spec = place.spec
    model, patch_model = models.PLACE_MODELS[spec.collection]
    list_doc = envelope(f'{place.one}List', place.plural, models.MapOf(
        model, description=f'{place.plural} keyed on {spec.key}'))
    one_doc = envelope(f'{place.one}Answer', place.one,
                       fields.Nested(model))
    deleted_doc = envelope(f'{place.one}Deleted', place.deleted,
                           fields.String(
                               example=place.key_example,
                               description=f'{spec.key} of the deleted '
                                           f'{spec.what}'))
    api.route(place.path)(list_resource(place, model, list_doc, one_doc))
    item = item_resource(place, model, patch_model, one_doc, deleted_doc)
    key_doc = next(f.description for f in spec.fields if f.name == spec.key)
    api.route(f'{place.path}/<{spec.key}>')(api.doc(params={
        spec.key: f'{key_doc}, e.g. {place.key_example} '
                  f'(case-insensitive)'})(item))


for _place in PLACES:
    add_routes(_place)
