"""
Swagger models: the shape of each record, request body and error.

They only document the API. The endpoints check their input and build
their answers themselves, so nothing here changes what the API does.
server/tests/test_swagger.py checks real answers against these models,
so the documentation cannot drift from the code.
"""
from flask_restx import Model, fields

import data.records as rec


class MapOf(fields.Raw):
    """
    An object whose keys are ids and whose values are all `model`s,
    such as {"MSG": {...venue...}, "TD_GARDEN": {...}}.

    flask-restx's own Wildcard field shows up in Swagger as a property
    named "*", so this one writes the JSON Schema form,
    additionalProperties, instead.
    """
    def __init__(self, model, **kwargs):
        super().__init__(**kwargs)
        self.model = model

    def schema(self):
        schema = super().schema()
        schema.update(type='object', additionalProperties={
            '$ref': f'#/definitions/{self.model.name}'})
        return schema


def text(description, example, required=True):
    return fields.String(required=required, description=description,
                         example=example)


ERROR = Model('Error', {
    'message': text('What went wrong', 'No venue found with id \'XYZ\'.'),
})

LEAGUE = Model('League', {
    'code': text('League code', 'NBA'),
    'name': text('League name', 'National Basketball Association'),
    'sport': text('Sport the league plays', 'Basketball'),
    'founded_year': fields.Integer(required=True, example=1946,
                                   description='Year the league began'),
})

TEAM = Model('Team', {
    'team_id': text('Team identifier', 'NYK'),
    'name': text('Team name', 'New York Knicks'),
    'league_code': text('Code of the team\'s league, see /leagues', 'NBA'),
    'venue_id': text('Identifier of the home venue, see /venues', 'MSG'),
    'founded_year': fields.Integer(
        required=True, example=1946,
        description='Year the franchise began or was awarded'),
    'conference': text('Conference', 'Eastern'),
    'division': text('Division; empty for MLS, which has none',
                     'Atlantic'),
})


# The Swagger field for each kind of field in data/records.py.
KIND_FIELDS = {
    'code': fields.String, 'id': fields.String, 'text': fields.String,
    'latitude': fields.Float, 'longitude': fields.Float,
    'count': fields.Integer,
}


def spec_model(name, spec, required=True):
    """
    A model built from a records.Spec, so the documented fields are
    always the ones the API checks. With required=False, for PATCH.
    """
    return Model(name, {
        field.name: KIND_FIELDS[field.kind](
            required=required, description=field.description,
            example=field.example)
        for field in spec.fields})


COUNTRY = spec_model('Country', rec.COUNTRY)
COUNTRY_PATCH = spec_model('CountryPatch', rec.COUNTRY, required=False)
STATE = spec_model('State', rec.STATE)
STATE_PATCH = spec_model('StatePatch', rec.STATE, required=False)
CITY = spec_model('City', rec.CITY)
CITY_PATCH = spec_model('CityPatch', rec.CITY, required=False)

# The full and the patch model for each place, by collection.
PLACE_MODELS = {
    rec.COUNTRY.collection: (COUNTRY, COUNTRY_PATCH),
    rec.STATE.collection: (STATE, STATE_PATCH),
    rec.CITY.collection: (CITY, CITY_PATCH),
}


def venue_fields(required):
    """The venue fields, all required or none, for the two models."""
    def number(kind, description, example):
        return kind(required=required, description=description,
                    example=example)

    return {
        'venue_id': text('Venue identifier, stored upper-case', 'MSG',
                         required),
        'name': text('Venue name', 'Madison Square Garden', required),
        'city': text('City', 'New York', required),
        'state_code': text('Two-letter state or province code', 'NY',
                           required),
        'country_code': text('Two-letter country code', 'US', required),
        'capacity': number(fields.Integer,
                           'Full seating capacity, a positive number',
                           19812),
        'opened_year': number(fields.Integer,
                              'Year the venue opened, from 1850 on', 1968),
        'latitude': number(fields.Float,
                           'Latitude in decimal degrees, -90 to 90',
                           40.7505),
        'longitude': number(fields.Float,
                            'Longitude in decimal degrees, -180 to 180',
                            -73.9934),
        'indoor': fields.Boolean(
            required=required, example=True,
            description='True for an indoor arena; false for an open or '
                        'retractable-roof stadium'),
    }


VENUE = Model('Venue', venue_fields(required=True))

VENUE_PATCH = Model('VenuePatch', venue_fields(required=False))

ROAD_TRIP_STOP = Model('RoadTripStop', {
    'latitude': fields.Float(required=True, example=40.7505,
                             description='Latitude, -90 to 90'),
    'longitude': fields.Float(required=True, example=-73.9934,
                              description='Longitude, -180 to 180'),
})

ROAD_TRIP = Model('RoadTrip', {
    'venues': fields.List(
        fields.Nested(ROAD_TRIP_STOP), required=True,
        description='Stops in the order visited. A whole venue record '
                    'also works, since it has both fields.'),
})

NEAREST = Model('NearestVenue', {
    'venue': fields.Nested(VENUE, required=True,
                           description='The closest venue'),
    'distance_miles': fields.Float(required=True, example=1.23,
                                   description='Distance to it in miles'),
})

BOTH_LEAGUES_CITY = Model('CityWithBothLeagues', {
    'country_code': text('Two-letter country code', 'US'),
    'state_code': text('Two-letter state or province code', 'NY'),
    'city': text('City', 'New York'),
    'leagues': fields.List(fields.String(example='MLS'), required=True,
                           description='Leagues with a team in the city'),
})

RECORDS = (ERROR, COUNTRY, COUNTRY_PATCH, STATE, STATE_PATCH, CITY,
           CITY_PATCH, LEAGUE, TEAM, VENUE, VENUE_PATCH, ROAD_TRIP_STOP,
           ROAD_TRIP, NEAREST, BOTH_LEAGUES_CITY)


def register(api):
    """Make every model above known to `api`'s Swagger page."""
    for model in RECORDS:
        api.add_model(model.name, model)
