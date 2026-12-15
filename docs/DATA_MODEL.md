# Data Model

The Pro Sports Venue Directory uses six collections to organize geographic information, venues, teams, and leagues.

## Countries
- `code`
- `name`

## States
- `abbrev`
- `name`
- `country_code`
- `latitude`
- `longitude`

The coordinates are the state's or province's center. The collection holds the 50 states, DC and Puerto Rico, plus Ontario, Quebec and British Columbia.

## Cities
- `city_id`
- `name`
- `state_abbrev`
- `latitude`
- `longitude`
- `population`

`city_id` is the city's name and state code, upper-case, joined by underscores, such as `NEW_YORK_NY` or `ST_LOUIS_MO`. The collection holds the 50 cities that have a venue. Coordinates and population come from Wikidata; population is the 2020 US census or the 2021 Canadian census.

## Venues
- `venue_id`
- `name`
- `city`
- `state_code`
- `country_code`
- `capacity`
- `opened_year`
- `latitude`
- `longitude`
- `indoor`

`capacity` is the venue's full capacity, even where a team sells fewer seats for its own games. `indoor` is false for a stadium with a retractable roof, such as BC Place.

## Teams
- `team_id`
- `name`
- `league_code`
- `venue_id`
- `founded_year`
- `conference`
- `division`

`founded_year` is when an NBA franchise began, including under earlier names and cities, and when an MLS team's franchise was awarded or founded. MLS has no divisions, so `division` is empty for its teams. Where an NBA and an MLS team would share a short code, such as `POR` or `MIN`, one of them has a different one.

## Leagues
- `code`
- `name`
- `sport`
- `founded_year`

## Relationships

Each collection links to related records using shared codes and identifiers. States reference their country through `country_code`, cities reference their state or province through `state_abbrev`, and venues reference their location through `city`, `state_code`, and `country_code`. Teams reference their home venue using `venue_id` and their league using `league_code`.

The API enforces the links among countries, states and cities, and from venues to them (see `data/records.py`). A state must name an existing country and a city an existing state. A country, state or city cannot be deleted while records refer to it, and the fields they refer to it by cannot change. Tests in `data/tests/test_records.py` check that every link in the CSV files leads to a record.

The project focuses on NBA and MLS teams, including those based in Canada. The `countries` collection therefore includes the United States (`US`) and Canada (`CA`), while the `states` collection includes all 50 US states alongside Ontario, Quebec, and British Columbia.
