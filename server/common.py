"""
What every group of endpoints shares: the Flask app, the Swagger `api`
they register on, and the helpers for reading requests, refusing
writes without a key, and documenting answers.
"""
import functools
import os
from http import HTTPStatus

from flask import Flask, request
from flask_restx import Api
from flask_cors import CORS

import werkzeug.exceptions as wz

import data.db_connect as dbc
import security.api_keys as api_keys
import server.models as models

app = Flask(__name__)
# Otherwise flask-restx adds "did you mean <route>?" to every 404, even
# when the route was right and only the id was unknown.
app.config['RESTX_ERROR_404_HELP'] = False
CORS(app)

API_KEY_HEADER = 'X-API-Key'
API_KEY_AUTH = 'apikey'
# Gives the Swagger page an Authorize button for entering a key.
api = Api(app, authorizations={
    API_KEY_AUTH: {
        'type': 'apiKey',
        'in': 'header',
        'name': API_KEY_HEADER,
    },
})
models.register(api)

# The deploy writes the commit it deployed to this file (see rebuild.sh),
# and every answer names it, so the deploy job can tell when the new
# code is the code answering.
VERSION_FILE = os.path.join(os.path.dirname(os.path.dirname(__file__)),
                            'VERSION')
VERSION_HEADER = 'X-App-Version'
UNKNOWN_VERSION = 'unknown'


def read_version(path=VERSION_FILE):
    """The commit in the VERSION file, or 'unknown' without one."""
    try:
        with open(path) as f:
            return f.read().strip() or UNKNOWN_VERSION
    except OSError:
        return UNKNOWN_VERSION


APP_VERSION = read_version()


@app.after_request
def add_version_header(response):
    """Name the running commit on every answer."""
    response.headers[VERSION_HEADER] = APP_VERSION
    return response


def envelope(name, key, field):
    """
    Document a success answer. Every one is an object with a single
    key, one of the *_RESP names, that holds the payload.
    """
    return api.model(name, {key: field})


def fails(status, description):
    """Document an error answer. Every one has the Error model's shape."""
    return api.response(status.value, description, models.ERROR)


def parse_float_args(names):
    """
    Read the named query parameters as floats, in the order given.

    Raises BadRequest (400) naming every missing parameter, or when a
    value cannot be parsed as a number. Range checks are left to the
    caller, since what counts as valid depends on the parameter.
    """
    missing = [name for name in names if name not in request.args]
    if missing:
        raise wz.BadRequest(
            f'Missing query parameter(s): {", ".join(missing)}.')
    try:
        return [float(request.args[name]) for name in names]
    except ValueError as err:
        raise wz.BadRequest(f'Query parameters must be numeric: {err}')


def parse_int_arg(name):
    """
    Read one optional query parameter as an integer.

    Returns None when the parameter is absent, which leaves the
    underlying default in place. Raises BadRequest (400) when the value
    is present but is not a whole number. Range checks are left to the
    caller, which lets the geo package stay the one place that decides
    what counts as a valid value.
    """
    if name not in request.args:
        return None
    raw = request.args[name]
    try:
        return int(raw)
    except ValueError:
        raise wz.BadRequest(
            f'{name!r} must be a whole number, got {raw!r}.')


def unavailable_when_db_is_down(fn):
    """
    Turn a DatabaseDown into a 503 Service Unavailable.

    The venue endpoints all read from MongoDB and all owe the client
    the same answer when it is not reachable. Stating the translation
    once as a decorator keeps it off four separate method bodies and
    keeps them from drifting apart, the same reasoning that put
    @needs_connection in data/db_connect.py.

    503 rather than 500: the request was valid and the server is fine,
    a dependency is missing. That is also what /states already answers
    in the same situation, so the API stays consistent.
    """
    @functools.wraps(fn)
    def wrapper(*args, **kwargs):
        try:
            return fn(*args, **kwargs)
        except dbc.DatabaseDown as err:
            raise wz.ServiceUnavailable(str(err))
    return wrapper


def needs_api_key(fn):
    """
    Refuse the request unless it carries a valid API key.

    For every endpoint that changes stored data; reads stay open. List
    it above @unavailable_when_db_is_down, so a refused request never
    reaches the database.

    Answers 401 for a missing or unknown key. With no usable keys
    configured it answers 503 rather than letting the write through,
    and leaves the reason in the server log.
    """
    @functools.wraps(fn)
    def wrapper(*args, **kwargs):
        try:
            owner = api_keys.key_owner(request.headers.get(API_KEY_HEADER))
        except api_keys.KeysNotConfigured as err:
            app.logger.error('Write refused: %s', err)
            raise wz.ServiceUnavailable(
                'API keys are not set up on this server, so changes are '
                'turned off.')
        if owner is None:
            raise wz.Unauthorized(
                f'A valid {API_KEY_HEADER} header is required.')
        return fn(*args, **kwargs)

    documented = api.doc(security=API_KEY_AUTH)(wrapper)
    return api.response(HTTPStatus.UNAUTHORIZED.value,
                        'Missing or unknown API key',
                        models.ERROR)(documented)
