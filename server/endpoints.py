"""
This is the file containing all of the endpoints for our flask app.
The endpoint called `endpoints` will return all available endpoints.
"""
import functools
from http import HTTPStatus

from flask import Flask, request
from flask_restx import Resource, Api, fields
from flask_cors import CORS

import werkzeug.exceptions as wz

import states.query as sqry
import data.db_connect as dbc
import data.load as data_load
import security.api_keys as api_keys
import server.models as models
from geo.distance import distance_miles
from geo.capacity import rank_venues_by_capacity
from geo.nearest import nearest_venue
from geo.road_trip import road_trip_miles
from geo.cities import cities_with_both_leagues

app = Flask(__name__)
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

ENDPOINT_EP = '/endpoints'
ENDPOINT_RESP = 'Available endpoints'
HELLO_EP = '/hello'
HELLO_RESP = 'hello'
STATES_EP = '/states'
STATES_RESP = 'States:'
STATE_RESP = 'State'
COUNTRIES_EP = '/countries'
COUNTRIES_RESP = 'Countries'
COUNTRY_RESP = 'Country'
LEAGUES_EP = '/leagues'
LEAGUES_RESP = 'Leagues'
LEAGUE_RESP = 'League'
DISTANCE_EP = '/distance'
DISTANCE_RESP = 'Distance (miles)'
DISTANCE_PARAMS = ('lat1', 'lon1', 'lat2', 'lon2')
ROAD_TRIP_EP = '/road_trip'
ROAD_TRIP_RESP = 'Total distance (miles)'
ROAD_TRIP_VENUES = 'venues'
VENUES_EP = '/venues'
VENUES_RESP = 'Venues'
VENUE_RESP = 'Venue'
DELETED_RESP = 'Deleted venue'
NEAREST_EP = f'{VENUES_EP}/nearest'
NEAREST_RESP = 'Nearest venue'
NEAREST_PARAMS = ('lat', 'lon')
BY_CAPACITY_EP = f'{VENUES_EP}/by_capacity'
BY_CAPACITY_RESP = 'Venues by capacity'
BY_CAPACITY_STATE = 'state'
BY_CAPACITY_COUNTRY = 'country'
BY_CAPACITY_LIMIT = 'limit'
TEAMS_EP = '/teams'
TEAMS_RESP = 'Teams'
TEAM_RESP = 'Team'
TEAMS_LEAGUE = 'league'
BOTH_LEAGUES_EP = '/cities/both_leagues'
BOTH_LEAGUES_RESP = 'Cities with both leagues'


def envelope(name, key, field):
    """
    Document a success answer. Every one is an object with a single
    key, one of the *_RESP names above, that holds the payload.
    """
    return api.model(name, {key: field})


def fails(status, description):
    """Document an error answer. Every one has the Error model's shape."""
    return api.response(status.value, description, models.ERROR)


HELLO_DOC = envelope('Hello', HELLO_RESP, fields.String(example='world'))
ENDPOINTS_DOC = envelope('EndpointList', ENDPOINT_RESP,
                         fields.List(fields.String(example=HELLO_EP)))
STATES_DOC = envelope('StateList', STATES_RESP, models.MapOf(
    models.STATE, description='States keyed on abbreviation'))
STATE_DOC = envelope('StateAnswer', STATE_RESP, fields.Nested(models.STATE))
COUNTRIES_DOC = envelope('CountryList', COUNTRIES_RESP, models.MapOf(
    models.COUNTRY, description='Countries keyed on code'))
COUNTRY_DOC = envelope('CountryAnswer', COUNTRY_RESP,
                       fields.Nested(models.COUNTRY))
LEAGUES_DOC = envelope('LeagueList', LEAGUES_RESP, models.MapOf(
    models.LEAGUE, description='Leagues keyed on code'))
LEAGUE_DOC = envelope('LeagueAnswer', LEAGUE_RESP,
                      fields.Nested(models.LEAGUE))
DISTANCE_DOC = envelope('Distance', DISTANCE_RESP, fields.Float(
    example=190.69, description='Great-circle distance in miles'))
ROAD_TRIP_DOC = envelope('RoadTripDistance', ROAD_TRIP_RESP, fields.Float(
    example=190.69, description='Sum of the legs in miles'))
VENUES_DOC = envelope('VenueList', VENUES_RESP, models.MapOf(
    models.VENUE, description='Venues keyed on venue_id'))
VENUE_DOC = envelope('VenueAnswer', VENUE_RESP, fields.Nested(models.VENUE))
DELETED_DOC = envelope('VenueDeleted', DELETED_RESP, fields.String(
    example='MSG', description='venue_id of the deleted venue'))
NEAREST_DOC = envelope('NearestVenueAnswer', NEAREST_RESP, fields.Nested(
    models.NEAREST, allow_null=True,
    description='Null only when there are no venues'))
BY_CAPACITY_DOC = envelope('VenuesByCapacity', BY_CAPACITY_RESP,
                           fields.List(fields.Nested(models.VENUE)))
TEAMS_DOC = envelope('TeamList', TEAMS_RESP, models.MapOf(
    models.TEAM, description='Teams keyed on team_id'))
TEAM_DOC = envelope('TeamAnswer', TEAM_RESP, fields.Nested(models.TEAM))
BOTH_LEAGUES_DOC = envelope('CitiesWithBothLeagues', BOTH_LEAGUES_RESP,
                            fields.List(fields.Nested(
                                models.BOTH_LEAGUES_CITY)))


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


@api.route(HELLO_EP)
class HelloWorld(Resource):
    """
    The purpose of the HelloWorld class is to have a simple test to see if the
    app is working at all.
    """
    @api.response(HTTPStatus.OK.value, 'Success', HELLO_DOC)
    def get(self):
        """
        Check that the server is running.

        Always answers {"hello": "world"}. It reads no data, so it
        works even when MongoDB is down, which makes it the quickest
        way to tell a server problem from a database problem.
        """
        return {HELLO_RESP: 'world'}


@api.route(ENDPOINT_EP)
class Endpoints(Resource):
    """
    This class will serve as live, fetchable documentation of what endpoints
    are available in the system.
    """
    @api.response(HTTPStatus.OK.value, 'Success', ENDPOINTS_DOC)
    def get(self):
        """
        List every URL this server answers.

        Returns the route of every endpoint, sorted, with path
        parameters in angle brackets, such as /venues/<venue_id>.
        Includes the Swagger page's own routes.
        """
        endpoints = sorted(rule.rule for rule in api.app.url_map.iter_rules())
        return {ENDPOINT_RESP: endpoints}


@api.route(STATES_EP)
class States(Resource):
    """
    The get method will return a list of all states in the database.
    """
    @api.response(HTTPStatus.OK.value, 'Success', STATES_DOC)
    @fails(HTTPStatus.SERVICE_UNAVAILABLE, 'MongoDB is not reachable')
    def get(self):
        """
        Return every state, keyed on its two-letter abbreviation.

        Each state has its name, capital, population and area. Answers
        503 when MongoDB is not reachable.
        """
        states = sqry.get_states()
        if states is None:
            raise wz.ServiceUnavailable('Database may be down.')
        return {STATES_RESP: states}


@api.route(f'{STATES_EP}/<abbrev>')
@api.doc(params={'abbrev': 'Two-letter state abbreviation, e.g. AL '
                           '(case-insensitive)'})
class State(Resource):
    """
    Look up a single state by its abbreviation.
    """
    @api.response(HTTPStatus.OK.value, 'Success', STATE_DOC)
    @fails(HTTPStatus.NOT_FOUND, 'State not found')
    def get(self, abbrev):
        """
        Return a single state by its two-letter abbreviation.

        The response holds the state's name, capital, population and area.
        Lookup is case-insensitive; unknown abbreviations return 404.
        """
        state = sqry.get_state(abbrev)
        if state is None:
            raise wz.NotFound(f'No state found with abbreviation '
                              f'{abbrev!r}.')
        return {STATE_RESP: state}


@api.route(COUNTRIES_EP)
class Countries(Resource):
    """
    Return the countries supported by the sports venue directory.
    """
    @api.response(HTTPStatus.OK.value, 'Success', COUNTRIES_DOC)
    @fails(HTTPStatus.SERVICE_UNAVAILABLE,
           'MongoDB is not reachable')
    @unavailable_when_db_is_down
    def get(self):
        """
        Return every country from the countries collection, keyed on
        code. Returns 503 when MongoDB is not reachable.
        """
        countries = data_load.load_countries()
        return {COUNTRIES_RESP: countries}


@api.route(LEAGUES_EP)
class Leagues(Resource):
    """
    Return the sports leagues supported by the directory.
    """
    @api.response(HTTPStatus.OK.value, 'Success', LEAGUES_DOC)
    @fails(HTTPStatus.SERVICE_UNAVAILABLE,
           'MongoDB is not reachable')
    @unavailable_when_db_is_down
    def get(self):
        """
        Return every league from the leagues collection, keyed on
        code. Returns 503 when MongoDB is not reachable.
        """
        leagues = data_load.load_leagues()
        return {LEAGUES_RESP: leagues}


@api.route(f'{COUNTRIES_EP}/<code>')
@api.doc(params={'code': 'Two-letter country code, e.g. US '
                         '(case-insensitive)'})
class Country(Resource):
    """
    Look up a single country by its code.
    """
    @api.response(HTTPStatus.OK.value, 'Success', COUNTRY_DOC)
    @fails(HTTPStatus.NOT_FOUND, 'Country not found')
    @fails(HTTPStatus.SERVICE_UNAVAILABLE,
           'MongoDB is not reachable')
    @unavailable_when_db_is_down
    def get(self, code):
        """
        Return a single country by its two-letter code.

        Lookup is case-insensitive; unknown codes return 404, and an
        unreachable MongoDB returns 503.
        """
        country = data_load.get_country(code)
        if country is None:
            raise wz.NotFound(f'No country found with code {code!r}.')
        return {COUNTRY_RESP: country}


@api.route(f'{LEAGUES_EP}/<code>')
@api.doc(params={'code': 'League code, e.g. NBA (case-insensitive)'})
class League(Resource):
    """
    Look up a single league by its code.
    """
    @api.response(HTTPStatus.OK.value, 'Success', LEAGUE_DOC)
    @fails(HTTPStatus.NOT_FOUND, 'League not found')
    @fails(HTTPStatus.SERVICE_UNAVAILABLE,
           'MongoDB is not reachable')
    @unavailable_when_db_is_down
    def get(self, code):
        """
        Return a single league by its code.

        Lookup is case-insensitive; unknown codes return 404, and an
        unreachable MongoDB returns 503.
        """
        league = data_load.get_league(code)
        if league is None:
            raise wz.NotFound(f'No league found with code {code!r}.')
        return {LEAGUE_RESP: league}


@api.route(DISTANCE_EP)
@api.doc(params={
    'lat1': 'Latitude of the first point, in decimal degrees (-90 to 90)',
    'lon1': 'Longitude of the first point, in decimal degrees (-180 to 180)',
    'lat2': 'Latitude of the second point, in decimal degrees (-90 to 90)',
    'lon2': 'Longitude of the second point, in decimal degrees (-180 to 180)',
})
class Distance(Resource):
    """
    Compute the great-circle distance between two coordinates.
    """
    @api.response(HTTPStatus.OK.value, 'Success', DISTANCE_DOC)
    @fails(HTTPStatus.BAD_REQUEST,
           'Missing, non-numeric or out-of-range coordinate')
    def get(self):
        """
        Return the distance in miles between two latitude/longitude points.

        All four query parameters are required. Missing, non-numeric,
        non-finite or out-of-range values return 400.
        """
        coords = parse_float_args(DISTANCE_PARAMS)
        try:
            miles = distance_miles(*coords)
        except ValueError as err:
            raise wz.BadRequest(f'Invalid coordinates: {err}')
        return {DISTANCE_RESP: miles}


@api.route(ROAD_TRIP_EP)
class RoadTrip(Resource):
    """
    Total up the great-circle distance of a multi-venue trip.
    """
    @api.expect(models.ROAD_TRIP, validate=False)
    @api.response(HTTPStatus.OK.value, 'Success', ROAD_TRIP_DOC)
    @fails(HTTPStatus.BAD_REQUEST,
           'Body is not JSON, or a venue has bad coordinates')
    def post(self):
        """
        Return the total mileage of a trip through venues, in order.

        Expects a JSON body of the form
        `{"venues": [{"latitude": 40.75, "longitude": -73.99}, ...]}`.
        A venue record from the venues data can be passed straight
        through, since it already carries both fields. An empty or
        single-venue list has zero travel distance.

        This is a POST rather than a GET because a trip has an
        unbounded number of stops, which does not fit in query
        parameters.
        """
        body = request.get_json(silent=True)
        if not isinstance(body, dict) or ROAD_TRIP_VENUES not in body:
            raise wz.BadRequest(
                f'JSON body must contain a {ROAD_TRIP_VENUES!r} key.')
        venues = body[ROAD_TRIP_VENUES]
        if not isinstance(venues, list):
            raise wz.BadRequest(
                f'{ROAD_TRIP_VENUES!r} must be a list of venues.')
        try:
            miles = road_trip_miles(venues)
        except ValueError as err:
            raise wz.BadRequest(f'Invalid venues: {err}')
        return {ROAD_TRIP_RESP: miles}


@api.route(VENUES_EP)
class Venues(Resource):
    """
    Return every NBA and MLS venue in the directory.
    """
    @api.doc(params={
        'country': 'Optional country code, e.g. US or CA '
                   '(case-insensitive)',
        'state': 'Optional state/province code, e.g. NY or ON '
                 '(case-insensitive)',
        'city': 'Optional city name, e.g. Toronto (case-insensitive)',
        'name': 'Optional part of the venue name, e.g. Garden '
                '(case-insensitive)',
    })
    @api.response(HTTPStatus.OK.value, 'Success', VENUES_DOC)
    @fails(HTTPStatus.SERVICE_UNAVAILABLE,
           'MongoDB is not reachable')
    @unavailable_when_db_is_down
    def get(self):
        """
        Return venues from the venues collection, keyed on venue_id.

        With no filters, returns every venue. Each filter keeps only
        the venues that match it, and filters combine. `name` matches
        any part of the name; the others must match exactly. A filter
        that matches nothing returns an empty result, not 404.
        Returns 503 when MongoDB is not reachable.
        """
        venues = data_load.load_venues()
        country = request.args.get('country')

        if country is not None:
            venues = {
                venue_id: venue
                for venue_id, venue in venues.items()
                if venue['country_code'].upper() == country.upper()
            }

        state = request.args.get('state')

        if state is not None:
            venues = {
                venue_id: venue
                for venue_id, venue in venues.items()
                if venue['state_code'].upper() == state.upper()
            }

        city = request.args.get('city')

        if city is not None:
            venues = {
                venue_id: venue
                for venue_id, venue in venues.items()
                if venue['city'].casefold() == city.casefold()
            }

        name = request.args.get('name')

        if name is not None:
            venues = {
                venue_id: venue
                for venue_id, venue in venues.items()
                if name.casefold() in venue['name'].casefold()
            }

        return {VENUES_RESP: venues}

    @api.expect(models.VENUE, validate=False)
    @api.response(HTTPStatus.CREATED.value, 'Venue created', VENUE_DOC)
    @fails(HTTPStatus.BAD_REQUEST,
           'Body is not a valid venue')
    @fails(HTTPStatus.CONFLICT,
           'A venue with that venue_id already exists')
    @fails(HTTPStatus.SERVICE_UNAVAILABLE,
           'MongoDB is not reachable')
    @needs_api_key
    @unavailable_when_db_is_down
    def post(self):
        """
        Create a venue from a JSON body and store it in MongoDB.

        Every field in `docs/DATA_MODEL.md` is required and no others
        are accepted: `venue_id`, `name`, `city`, `state_code`,
        `country_code`, `capacity`, `opened_year`, `latitude`,
        `longitude`, `indoor`. `venue_id` is stored upper-cased.

        Returns 201 with the stored record and a `Location` header,
        400 for an invalid body, 409 when the id is taken, and 503
        when MongoDB is unreachable.
        """
        body = request.get_json(silent=True)
        try:
            venue = data_load.create_venue(body)
        except data_load.VenueExists as err:
            raise wz.Conflict(str(err))
        except ValueError as err:
            raise wz.BadRequest(f'Invalid venue: {err}.')
        location = f'{VENUES_EP}/{venue[data_load.VENUE_ID]}'
        return ({VENUE_RESP: venue}, HTTPStatus.CREATED,
                {'Location': location})


@api.route(f'{VENUES_EP}/<venue_id>')
@api.doc(params={'venue_id': 'Venue identifier, e.g. MSG '
                             '(case-insensitive)'})
class Venue(Resource):
    """
    Look up a single venue by its identifier.
    """
    @api.response(HTTPStatus.OK.value, 'Success', VENUE_DOC)
    @fails(HTTPStatus.NOT_FOUND, 'Venue not found')
    @fails(HTTPStatus.SERVICE_UNAVAILABLE,
           'MongoDB is not reachable')
    @unavailable_when_db_is_down
    def get(self, venue_id):
        """
        Return a single venue by its venue_id.

        Lookup is case-insensitive; unknown identifiers return 404,
        and an unreachable MongoDB returns 503.
        """
        venue = data_load.get_venue(venue_id)
        if venue is None:
            raise wz.NotFound(f'No venue found with id {venue_id!r}.')
        return {VENUE_RESP: venue}

    @api.response(HTTPStatus.OK.value, 'Venue deleted', DELETED_DOC)
    @fails(HTTPStatus.NOT_FOUND, 'Venue not found')
    @fails(HTTPStatus.SERVICE_UNAVAILABLE,
           'MongoDB is not reachable')
    @needs_api_key
    @unavailable_when_db_is_down
    def delete(self, venue_id):
        """
        Delete one venue from MongoDB by its venue_id.

        Lookup is case-insensitive, matching the GET on this route.
        An unknown id returns 404 rather than succeeding quietly: a
        strict reading of HTTP would let DELETE be idempotent and
        answer 200 either way, but this route's GET already answers
        404 for an unknown id, and a caller deleting a venue that was
        never there has almost certainly got the id wrong.

        Returns 200 with the id that was removed, which keeps every
        response on this API a keyed JSON object. 204 No Content would
        also be defensible and would carry no body.
        """
        if not data_load.delete_venue(venue_id):
            raise wz.NotFound(f'No venue found with id {venue_id!r}.')
        return {DELETED_RESP: venue_id.strip().upper()}

    @api.expect(models.VENUE, validate=False)
    @api.response(HTTPStatus.OK.value, 'Venue updated', VENUE_DOC)
    @fails(HTTPStatus.BAD_REQUEST,
           'Body is not a valid venue, or its venue_id does '
           'not match the path')
    @fails(HTTPStatus.NOT_FOUND, 'Venue not found')
    @fails(HTTPStatus.SERVICE_UNAVAILABLE,
           'MongoDB is not reachable')
    @needs_api_key
    @unavailable_when_db_is_down
    def put(self, venue_id):
        """
        Replace one venue in MongoDB with the JSON body.

        A full replacement, so every field POST requires is required
        here too, validated by the same rules -- an update cannot put
        the collection into a state a create would have refused. The
        body's `venue_id` must match the path; renaming is not what
        this route does.

        Lookup is case-insensitive. An unknown id returns 404 rather
        than creating the venue, because POST owns creation and its
        409-on-duplicate contract.

        Returns 200 with the stored record, 400 for an invalid body or
        a mismatched id, 404 for an unknown id, and 503 when MongoDB
        is unreachable.
        """
        body = request.get_json(silent=True)
        try:
            venue = data_load.update_venue(venue_id, body)
        except ValueError as err:
            raise wz.BadRequest(f'Invalid venue: {err}.')
        if venue is None:
            raise wz.NotFound(f'No venue found with id {venue_id!r}.')
        return {VENUE_RESP: venue}

    @api.expect(models.VENUE_PATCH, validate=False)
    @api.response(HTTPStatus.OK.value, 'Venue updated', VENUE_DOC)
    @fails(HTTPStatus.BAD_REQUEST,
           'The patch is unusable, or the merged venue would '
           'not be valid')
    @fails(HTTPStatus.NOT_FOUND, 'Venue not found')
    @fails(HTTPStatus.SERVICE_UNAVAILABLE,
           'MongoDB is not reachable')
    @needs_api_key
    @unavailable_when_db_is_down
    def patch(self, venue_id):
        """
        Change some of one venue's fields in MongoDB.

        Send only the fields you want changed; the rest keep their
        stored values. Use PUT to replace a venue outright.

        The merged result is validated by the same rules a create
        uses, so a patch cannot leave the collection in a state POST
        would have refused. An empty patch is a 400 rather than a
        silent success, and `venue_id` cannot be changed -- renaming
        needs a uniqueness check against the new id and is not what
        this route does.

        Returns 200 with the full stored record, 400 for an unusable
        patch, 404 for an unknown id, and 503 when MongoDB is
        unreachable.
        """
        body = request.get_json(silent=True)
        try:
            venue = data_load.patch_venue(venue_id, body)
        except ValueError as err:
            raise wz.BadRequest(f'Invalid patch: {err}.')
        if venue is None:
            raise wz.NotFound(f'No venue found with id {venue_id!r}.')
        return {VENUE_RESP: venue}


@api.route(NEAREST_EP)
@api.doc(params={
    'lat': 'Latitude to search from, in decimal degrees (-90 to 90)',
    'lon': 'Longitude to search from, in decimal degrees (-180 to 180)',
})
class NearestVenue(Resource):
    """
    Find the venue closest to a coordinate.
    """
    @api.response(HTTPStatus.OK.value, 'Success', NEAREST_DOC)
    @fails(HTTPStatus.BAD_REQUEST,
           'Missing, non-numeric or out-of-range coordinate')
    @fails(HTTPStatus.SERVICE_UNAVAILABLE,
           'MongoDB is not reachable')
    @unavailable_when_db_is_down
    def get(self):
        """
        Return the closest venue to lat/lon and its distance in miles.

        Both query parameters are required. Missing, non-numeric,
        non-finite or out-of-range values return 400, and an
        unreachable MongoDB returns 503.
        """
        lat, lon = parse_float_args(NEAREST_PARAMS)
        venues = list(data_load.load_venues().values())
        try:
            result = nearest_venue(lat, lon, venues)
        except ValueError as err:
            raise wz.BadRequest(f'Invalid coordinates: {err}')
        return {NEAREST_RESP: result}


@api.route(BY_CAPACITY_EP)
@api.doc(params={
    BY_CAPACITY_STATE: 'Optional two-letter state/province code, e.g. NY '
                       '(case-insensitive)',
    BY_CAPACITY_COUNTRY: 'Optional two-letter country code, e.g. CA for '
                         'Canada (case-insensitive)',
    BY_CAPACITY_LIMIT: 'Optional positive whole number; return only the '
                       'top N venues',
})
class VenuesByCapacity(Resource):
    """
    Rank venues by seating capacity.
    """
    @api.response(HTTPStatus.OK.value, 'Success', BY_CAPACITY_DOC)
    @fails(HTTPStatus.BAD_REQUEST,
           'Non-numeric or non-positive limit')
    @fails(HTTPStatus.SERVICE_UNAVAILABLE,
           'MongoDB is not reachable')
    @unavailable_when_db_is_down
    def get(self):
        """
        Return venues sorted by capacity, largest first.

        Pass `state` to limit the ranking to one state or province, and
        `country` to limit it to one country; a code with no venues
        returns an empty list. Pass `limit` to return only the top N.
        The filters combine, and `state` and `country` are judged
        separately -- `state=CA` means California, `country=CA` means
        Canada.
        """
        state = request.args.get(BY_CAPACITY_STATE)
        country = request.args.get(BY_CAPACITY_COUNTRY)
        limit = parse_int_arg(BY_CAPACITY_LIMIT)
        venues = list(data_load.load_venues().values())
        try:
            ranked = rank_venues_by_capacity(venues, state_code=state,
                                             country_code=country,
                                             limit=limit)
        except ValueError as err:
            raise wz.BadRequest(f'Invalid ranking request: {err}')
        return {BY_CAPACITY_RESP: ranked}


@api.route(TEAMS_EP)
@api.doc(params={
    TEAMS_LEAGUE: 'Optional league code, e.g. NBA or MLS (case-insensitive)',
})
class Teams(Resource):
    """
    Return the NBA and MLS teams in the directory.
    """
    @api.response(HTTPStatus.OK.value, 'Success', TEAMS_DOC)
    @fails(HTTPStatus.SERVICE_UNAVAILABLE,
           'MongoDB is not reachable')
    @unavailable_when_db_is_down
    def get(self):
        """
        Return every team, keyed on team_id.

        Each team carries its league_code and the venue_id of its home
        venue, so a client can follow either link to /leagues or
        /venues. Pass `league` to keep only one league's teams; a code
        with no teams returns an empty result rather than 404. Read
        from MongoDB; 503 when the database is unreachable.
        """
        teams = data_load.load_teams()
        league = request.args.get(TEAMS_LEAGUE)
        if league is not None:
            teams = {
                team_id: team
                for team_id, team in teams.items()
                if team[data_load.LEAGUE_CODE].upper() == league.upper()
            }
        return {TEAMS_RESP: teams}


@api.route(f'{TEAMS_EP}/<team_id>')
@api.doc(params={'team_id': 'Team identifier, e.g. NYK (case-insensitive)'})
class Team(Resource):
    """
    Look up a single team by its identifier.
    """
    @api.response(HTTPStatus.OK.value, 'Success', TEAM_DOC)
    @fails(HTTPStatus.NOT_FOUND, 'Team not found')
    @fails(HTTPStatus.SERVICE_UNAVAILABLE,
           'MongoDB is not reachable')
    @unavailable_when_db_is_down
    def get(self, team_id):
        """
        Return a single team by its team_id.

        Lookup is case-insensitive; unknown identifiers return 404,
        and an unreachable MongoDB returns 503.
        """
        team = data_load.get_team(team_id)
        if team is None:
            raise wz.NotFound(f'No team found with id {team_id!r}.')
        return {TEAM_RESP: team}


def get_team_home_venue(team_id):
    """Return a team's home venue or raise NotFound."""
    team = data_load.get_team(team_id)
    if team is None:
        raise wz.NotFound(f'No team found with id {team_id!r}.')

    venue = data_load.get_venue(team[data_load.VENUE_ID])
    if venue is None:
        raise wz.NotFound(f'No home venue found for {team_id!r}.')

    return venue


@api.route(f'{TEAMS_EP}/<team_id>/venue')
@api.doc(params={'team_id': 'Team identifier, e.g. NYK (case-insensitive)'})
class TeamVenue(Resource):
    """Retrieve a team's home venue."""

    @api.response(HTTPStatus.OK.value, 'Success', VENUE_DOC)
    @fails(HTTPStatus.NOT_FOUND, 'Team or venue not found')
    @fails(HTTPStatus.SERVICE_UNAVAILABLE,
           'MongoDB is not reachable')
    @unavailable_when_db_is_down
    def get(self, team_id):
        """
        Return a team's home venue.

        Follows the team's venue_id to the venues collection. The id
        is case-insensitive. Returns 404 when the team is unknown or
        its venue is missing, and 503 when MongoDB is not reachable.
        """
        venue = get_team_home_venue(team_id)
        return {VENUE_RESP: venue}


@api.route(f'{TEAMS_EP}/<team_id>/distance/<other_team_id>')
@api.doc(params={
    'team_id': 'First team identifier, e.g. NYK',
    'other_team_id': 'Second team identifier, e.g. BOS',
})
class TeamDistance(Resource):
    """Calculate the distance between two teams' home venues."""

    @api.response(HTTPStatus.OK.value, 'Success', DISTANCE_DOC)
    @fails(HTTPStatus.NOT_FOUND, 'Team or venue not found')
    @fails(HTTPStatus.SERVICE_UNAVAILABLE,
           'MongoDB is not reachable')
    @unavailable_when_db_is_down
    def get(self, team_id, other_team_id):
        """
        Return the distance in miles between two teams' home venues.

        The great-circle distance between the two venues' coordinates,
        as /distance computes it. Ids are case-insensitive. Returns 404
        when either team or its venue is missing, and 503 when MongoDB
        is not reachable.
        """
        first = get_team_home_venue(team_id)
        second = get_team_home_venue(other_team_id)

        miles = distance_miles(
            first['latitude'], first['longitude'],
            second['latitude'], second['longitude'],
        )

        return {DISTANCE_RESP: miles}


@api.route(BOTH_LEAGUES_EP)
class CitiesBothLeagues(Resource):
    """Find cities containing both NBA and MLS teams."""

    @api.response(HTTPStatus.OK.value, 'Success', BOTH_LEAGUES_DOC)
    @fails(HTTPStatus.SERVICE_UNAVAILABLE,
           'MongoDB is not reachable')
    @unavailable_when_db_is_down
    def get(self):
        """
        Return the cities that have both an NBA and an MLS team.

        A team's city is its home venue's city. Each result names the
        city, its state and country codes, and the leagues found there,
        sorted by country, state and city. Returns 503 when MongoDB is
        not reachable.
        """
        teams = data_load.load_teams()
        venues = data_load.load_venues()
        cities = cities_with_both_leagues(teams, venues)

        return {BOTH_LEAGUES_RESP: cities}
