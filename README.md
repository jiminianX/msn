# Pro Sports Venue Directory

[![CI](https://github.com/jiminianX/msn/actions/workflows/main.yml/badge.svg)](https://github.com/jiminianX/msn/actions/workflows/main.yml)

The Pro Sports Venue Directory is a REST API built with Flask that organizes NBA and MLS teams and their home venues by country, state/province, city, venue, and team. In addition to basic CRUD operations, the project will support geographic queries such as finding the nearest venue to a coordinate, calculating the distance between teams' arenas or stadiums, and identifying cities with teams in both leagues. The API focuses on venue and team information, not live scores or game statistics.

## Current Status

The venue and team endpoints are complete and backed by MongoDB; cities and the remaining collections are still to come. The following endpoints are implemented:

| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/hello` | Returns a basic greeting to verify that the API is running. |
| GET | `/endpoints` | Lists available API endpoints. |
| GET | `/states` | Returns three hardcoded states (503 if the database is down). |
| GET | `/states/<abbrev>` | Returns one state by its two-letter abbreviation. |
| GET | `/countries` | Lists the supported countries. |
| GET | `/countries/<code>` | Returns one country by its two-letter code. |
| GET | `/leagues` | Lists the supported leagues. |
| GET | `/leagues/<code>` | Returns one league by its code, e.g. `NBA`. |
| GET | `/venues?country=&state=` | Lists every NBA and MLS venue, keyed on `venue_id`. Both filters are optional, case-insensitive, and combine; `country` is a country code, `state` a state/province code. An unknown code returns an empty result rather than 404. Read from MongoDB; 503 if the database is unreachable. |
| POST | `/venues` | Creates a venue from a JSON body and stores it in MongoDB. All ten fields in `docs/DATA_MODEL.md` are required and no others are accepted; `venue_id` is stored upper-cased. Returns 201 with a `Location` header, 400 for an invalid body, 409 if the `venue_id` is taken, 503 if the database is unreachable. |
| GET | `/venues/<venue_id>` | Returns one venue, e.g. `/venues/MSG`. Read from MongoDB; 503 if the database is unreachable. |
| PATCH | `/venues/<venue_id>` | Changes some of one venue's fields in MongoDB; send only what should change. The merged result is validated by the same rules a create uses, and `venue_id` cannot be changed. Returns 200 with the full record, 400 for an unusable patch, 404 for an unknown id, 503 if the database is unreachable. |
| DELETE | `/venues/<venue_id>` | Deletes one venue from MongoDB, e.g. `/venues/MSG`. Case-insensitive. Returns 200 with the id removed, 404 for an unknown id, 503 if the database is unreachable. |
| GET | `/venues/nearest?lat=&lon=` | Returns the venue closest to a coordinate and its distance in miles. Read from MongoDB; 503 if the database is unreachable. |
| GET | `/venues/by_capacity?state=&country=&limit=` | Ranks venues by capacity, largest first. All three filters are optional and combine; `state` is a state/province code, `country` a country code, `limit` a positive whole number. Read from MongoDB; 503 if the database is unreachable. |
| GET | `/teams?league=` | Lists every NBA and MLS team, keyed on `team_id`, with its `league_code` and home `venue_id`. `league` is an optional, case-insensitive league code; an unknown code returns an empty result. Read from MongoDB; 503 if the database is unreachable. |
| GET | `/teams/<team_id>` | Returns one team, e.g. `/teams/NYK`. Case-insensitive; 404 for an unknown id. Read from MongoDB; 503 if the database is unreachable. |
| GET | `/distance?lat1=&lon1=&lat2=&lon2=` | Returns the great-circle distance in miles between two points. |
| POST | `/road_trip` | Totals the mileage of a trip through a JSON list of venues, in order. |
| GET | `/swagger.json` | Returns the API's Swagger specification. |

Path lookups are case-insensitive and return 404 for unknown codes. Missing or invalid query parameters return 400.

**Current limitations:**
- State data currently consists of three hardcoded entries instead of records from MongoDB.
- Country, league, and team data is read from CSV files in `data/` rather than MongoDB.
- The venue endpoints read from MongoDB; the remaining collections have not been migrated yet.

## Prerequisites

Before setting up the project, ensure you have:

- Python 3.9 or newer
- Git
- Make
- MongoDB configured to run on port `27017`

## Development Setup

Clone the repository and navigate into the project directory:

```bash
git clone https://github.com/jiminianX/msn.git
cd msn
```

Create a Python virtual environment:

```bash
python3 -m venv geodata2026-venv
```

Activate the environment:

```bash
source geodata2026-venv/bin/activate
```

Install the project's development dependencies:

```bash
make dev_env
```

Set the Python module search path:

```bash
export PYTHONPATH=$(pwd)
```

**Important:** The `PYTHONPATH` configuration is required so that the development server and tests can import the project's packages by their top-level names. Without it, imports may fail.

These commands assume a Bash-compatible shell.

## Seeding the Database

The venue endpoints read from MongoDB, so a fresh checkout needs its data loaded once. The CSV files in `data/` are the source of truth in version control; this step copies them into the database.

Start MongoDB first. On macOS with Homebrew:

```bash
brew tap mongodb/brew
brew install mongodb-community
brew services start mongodb-community
```

Then seed:

```bash
make seed
```

Expected output:

```
venues: 16 records
countries: 2 records
leagues: 2 records
teams: 16 records
```

Seeding is idempotent — each document is upserted on its natural key, so running it again refreshes the records rather than duplicating them. Re-run it after editing a CSV.

If MongoDB is not running, `make seed` exits non-zero and the venue endpoints return 503. Every other endpoint keeps working.

The test suite does not require MongoDB: it substitutes the storage layer at a seam, so `make all_tests` passes with or without a database running. To run the suite against a real seeded database instead, set `RUN_DB_INTEGRATION=1`.

## Running the Application

Start the local Flask development server:

```bash
./local.sh
```

The application will be available at:

http://127.0.0.1:8000

The Swagger UI is accessible at the root URL.

## API Keys

Reading is open to everyone. Creating, changing or deleting a venue (`POST`, `PUT`, `PATCH` and `DELETE` on `/venues`) needs a key in the `X-API-Key` header:

```bash
curl -X PATCH https://jojimi.pythonanywhere.com/venues/MSG \
  -H "X-API-Key: YOUR_KEY" -H "Content-Type: application/json" \
  -d '{"capacity": 19812}'
```

In the Swagger UI, click **Authorize** and paste the key instead. A missing or unknown key returns 401.

The server reads its keys from the `API_KEYS` environment variable, as `name:key` pairs separated by commas. Each person has their own, so one can be revoked by removing its entry and reloading. If `API_KEYS` is not set, these requests return 503. Never commit a key.

To create keys, run `python -m security.api_keys NAME [NAME ...]` with one name per person.

To make changes against a local server, start it with a key of your own: `API_KEYS=me:local-key ./local.sh`.

## Running Tests

Run the complete project test suite:

```bash
make all_tests
```

This command runs flake8 linting and pytest tests for the project's packages.

## Using MongoDB Atlas (Cloud)

Set `CLOUD_MONGO=1` to use a MongoDB Atlas cluster instead of a local `mongod`. The connection is configured entirely from the environment:

| Variable | Example | Meaning |
|----------|---------|---------|
| `CLOUD_MONGO` | `1` | Use Atlas instead of `localhost:27017`. |
| `MONGO_HOST` | `cluster0.abc12.mongodb.net` | The cluster host from Atlas's **Connect → Drivers** string (the part after `@`). |
| `MONGO_USER` | `msn-app` | An Atlas database user. |
| `MONGO_PASSWD` | | That user's password. Never commit it. |

If any of the last three is missing, the server reports which ones. To load the CSV data into Atlas, run `make seed` with these variables set.

## Deploying to PythonAnywhere

The API connects to MongoDB over a non-HTTP connection, which PythonAnywhere allows **only on paid accounts**. On a free account, the database-backed endpoints return 503.

1. In a PythonAnywhere Bash console, clone the repo and create a virtualenv with the newest Python offered, for example `mkvirtualenv --python=python3.13 msn-venv`. Then run `pip install -r requirements.txt`.
2. On the **Web** tab, add a new web app with **Manual configuration**, choosing the same Python version as the virtualenv, and set its virtualenv to `msn-venv`.
3. Edit the WSGI file linked from the Web tab so that it contains only:

   ```python
   import os
   import sys

   os.environ['CLOUD_MONGO'] = '1'
   os.environ['MONGO_HOST'] = 'cluster0.abc12.mongodb.net'
   os.environ['MONGO_USER'] = 'msn-app'
   os.environ['MONGO_PASSWD'] = 'your-atlas-password'
   os.environ['API_KEYS'] = 'name1:key1,name2:key2'  # see API Keys above

   path = '/home/YOUR_PA_USERNAME/msn'
   if path not in sys.path:
       sys.path.append(path)

   from server.endpoints import app as application  # noqa
   ```

4. In Atlas, under **Network Access**, allow `0.0.0.0/0`. PythonAnywhere's outbound IP addresses are not fixed.
5. Click **Reload** on the Web tab, then open `https://YOUR_PA_USERNAME.pythonanywhere.com/venues`. If it fails, check the error log linked from the Web tab.

## Planned Features

Still to come:

- Write endpoints (POST/DELETE) for teams, and CRUD endpoints for cities and states/provinces.
- Calculating distances between two teams' home venues.
- Identifying cities with both NBA and MLS teams.
- Moving the countries, leagues, and states collections from CSV/hardcoded data into MongoDB.

## Team

- Joseph Jiminian
- Jason Legarda
- Angel Perez