# Pro Sports Venue Directory

[![CI](https://github.com/jiminianX/msn/actions/workflows/main.yml/badge.svg)](https://github.com/jiminianX/msn/actions/workflows/main.yml)

A directory of all 60 NBA and MLS teams and the venues they play in. It has two parts:

- **A REST API**, built with Flask and MongoDB. It keeps related collections of countries, states, cities, venues, teams and leagues, with create, read, update and delete for the places and the venues. It also answers geographic questions such as which venue is nearest, how far apart two teams play, and which cities have a team in both leagues.
- **A web page**, built with React, that shows each venue and its team. You can search by venue, city or team, and filter by league.

The project covers teams and venues, not live scores or game statistics.

## Live Site

| | |
|---|---|
| Web page | https://jiminianx.github.io/msn/ |
| API documentation (Swagger) | https://jojimi.pythonanywhere.com |
| Example request | https://jojimi.pythonanywhere.com/venues |

## Project Layout

| Folder | Contents |
|--------|----------|
| `server/` | The Flask endpoints: `places.py` for countries, states and cities, `endpoints.py` for the rest, `common.py` for what they share, and `models.py` for the Swagger models. |
| `data/` | The database code, the CSV files, the script that loads them, the RAM cache, and `records.py`, which checks and stores countries, states and cities. |
| `geo/` | Distance, nearest venue, capacity ranking, road trips and shared cities. |
| `security/` | The API keys that protect changes to the data. |
| `frontend/` | The React web page. |
| `docs/` | The [data model](docs/DATA_MODEL.md) and MongoDB setup notes. |

## API Endpoints

Path lookups and filters ignore case. Filters are optional and can be combined.

**Venues**

| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/venues?country=&state=&city=&name=` | Lists venues, keyed on `venue_id`. `name` matches part of a name; the other filters match exactly. |
| GET | `/venues/<venue_id>` | Returns one venue, e.g. `/venues/MSG`. |
| POST | `/venues` | Creates a venue. All ten fields in the [data model](docs/DATA_MODEL.md) are required and no others are accepted. Returns 201, or 409 if the `venue_id` is taken. **Needs a key.** |
| PUT | `/venues/<venue_id>` | Replaces a venue. Takes the same fields as POST, and `venue_id` must match the path. **Needs a key.** |
| PATCH | `/venues/<venue_id>` | Changes only the fields you send. `venue_id` cannot be changed. **Needs a key.** |
| DELETE | `/venues/<venue_id>` | Deletes a venue. **Needs a key.** |
| GET | `/venues/nearest?lat=&lon=` | Returns the venue closest to a coordinate, and its distance in miles. |
| GET | `/venues/by_capacity?state=&country=&limit=` | Ranks venues by capacity, largest first. |

**Countries, states and cities**

Each works the same way. Creating, changing or deleting needs a key.

| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/countries` | Lists the countries, keyed on `code`. |
| GET | `/states?country=` | Lists the 50 states, DC, Puerto Rico and three Canadian provinces, keyed on `abbrev`. |
| GET | `/cities?state=&name=` | Lists the 50 cities with a venue, keyed on `city_id`, such as `TORONTO_ON`. `name` matches part of a name. |
| GET | `/countries/<code>`, `/states/<abbrev>`, `/cities/<city_id>` | Returns one, e.g. `/cities/TORONTO_ON`. |
| POST | `/countries`, `/states`, `/cities` | Creates one. Every field in the [data model](docs/DATA_MODEL.md) is required and no others are accepted. Returns 201, or 409 if the key is taken. **Needs a key.** |
| PUT | `/<collection>/<key>` | Replaces one. The key in the body must match the path. **Needs a key.** |
| PATCH | `/<collection>/<key>` | Changes only the fields you send. The key cannot change. **Needs a key.** |
| DELETE | `/<collection>/<key>` | Deletes one. **Needs a key.** |

The collections are related, and the API keeps them consistent:

- A state's `country_code` must name a country, and a city's `state_abbrev` must name a state.
- A country with states, a state with cities or venues, or a city with venues cannot be deleted: that returns 409.
- For the same reason, a city that has venues cannot be renamed or moved to another state, and a state with venues cannot move to another country.

**Teams**

| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/teams?league=` | Lists teams, keyed on `team_id`, each with its league and home venue. |
| GET | `/teams/<team_id>` | Returns one team, e.g. `/teams/NYK`. |
| GET | `/teams/<team_id>/venue` | Returns a team's home venue. |
| GET | `/teams/<team_id>/distance/<other_team_id>` | Returns the miles between two teams' home venues, e.g. `/teams/NYK/distance/TOR`. |
| GET | `/cities/both_leagues` | Lists the cities with both an NBA and an MLS team. |

**Distances**

| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/distance?lat1=&lon1=&lat2=&lon2=` | Returns the great-circle distance in miles between two points. |
| POST | `/road_trip` | Totals the mileage of a trip through a JSON list of venues, in order. Stores nothing, so it needs no key. |

**Leagues and utilities**

| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/leagues`, `/leagues/<code>` | Lists the leagues, or returns one, e.g. `/leagues/NBA`. |
| GET | `/hello` | Returns a greeting, to check that the API is running. |
| GET | `/endpoints` | Lists the available endpoints. |
| GET | `/swagger.json` | Returns the API's Swagger specification. |

**Errors**

| Status | Meaning |
|--------|---------|
| 400 | A parameter or the request body is missing or invalid. |
| 401 | The request needs an API key, and the key is missing or unknown. See [API Keys](#api-keys). |
| 404 | Nothing has that id or code. A filter that matches nothing returns an empty result instead. |
| 409 | A record with that key already exists, or other records still refer to the one being deleted or changed. |
| 503 | MongoDB is unreachable, or the server has no API keys set up. |

**Current limitations**

- Venues are not yet checked against the cities, states and countries collections when they are created or changed.
- Team and venue details were checked in December 2026. Teams move and venues are renamed, so the CSV files in `data/` need an update from time to time.

## Prerequisites

Before setting up the project, ensure you have:

- Python 3.9 or newer
- Git
- Make
- MongoDB configured to run on port `27017`
- Node.js 24, for the web page only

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

The API reads its data from MongoDB, so a fresh checkout needs its data loaded once. The CSV files in `data/` are the source of truth in version control; this step copies them into the database.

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
countries: 2 records
states: 55 records
cities: 50 records
venues: 60 records
leagues: 2 records
teams: 60 records
```

Seeding is idempotent — each document is upserted on its natural key, so running it again refreshes the records rather than duplicating them. Re-run it after editing a CSV.

If MongoDB is not running, `make seed` exits non-zero and every endpoint that reads stored data returns 503, once its [cached](#caching) copy is older than 60 seconds. Only `/hello`, `/endpoints`, `/distance`, `/road_trip` and the Swagger pages keep working.

The test suite does not require MongoDB: it substitutes the storage layer at a seam, so `make all_tests` passes with or without a database running. To run the suite against a real seeded database instead, set `RUN_DB_INTEGRATION=1`.

## Running the API

Start the local Flask development server:

```bash
./local.sh
```

The application will be available at:

http://127.0.0.1:8000

The Swagger UI is accessible at the root URL. Every endpoint there has a summary, a description, its parameters, the shape of its request body and of each response, and what each error means. Under **Models**, each record lists its fields with a description and an example. To send a change, click **Authorize**, enter an API key, then use **Try it out** on that endpoint.

`server/tests/test_swagger.py` fails if an endpoint is missing any of these. It also sends a real request to every read endpoint and checks the answer against its documented shape, so the documentation cannot drift from the code.

## Caching

The API keeps each collection (countries, states, cities, leagues, teams and venues) in RAM for 60 seconds, in [data/cache.py](data/cache.py). Within that time a request is answered without reading MongoDB. After it, the next request reads the collection again.

- **Changes through the API show at once.** Every POST, PUT, PATCH and DELETE clears the cache of the collection it changed.
- **Changes made elsewhere show within 60 seconds,** such as seeding or editing MongoDB directly.
- **Each server process has its own cache.** If PythonAnywhere runs more than one, a process that did not handle a write can serve the old venue data for up to 60 seconds.
- **If MongoDB goes down,** data read in the last 60 seconds is still served. After that, requests return 503 as before. A failed read is never cached.

To change how long data is kept, change `TTL_SECONDS` in `data/cache.py`.

## Running the Web Page

With the API running, open a second terminal:

```bash
cd frontend
npm install
npm run dev
```

Then open http://localhost:5173. The page uses the API at `http://localhost:8000` unless `VITE_API_URL` says otherwise; see [`frontend/README.md`](frontend/README.md).

## API Keys

Reading is open to everyone. Creating, changing or deleting a country, state, city or venue (`POST`, `PUT`, `PATCH` and `DELETE`) needs a key in the `X-API-Key` header:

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

For the API, this runs flake8 and pytest on every Python package:

```bash
make all_tests
```

Each package must keep at least 95% of its code covered by tests, or the run fails.

For the web page:

```bash
cd frontend
npm test
npm run lint
```

GitHub runs both sets on every pull request, and again on every merge to `master` before deploying.

## Using MongoDB Atlas (Cloud)

Set `CLOUD_MONGO=1` to use a MongoDB Atlas cluster instead of a local `mongod`. The connection is configured entirely from the environment:

| Variable | Example | Meaning |
|----------|---------|---------|
| `CLOUD_MONGO` | `1` | Use Atlas instead of `localhost:27017`. |
| `MONGO_HOST` | `cluster0.abc12.mongodb.net` | The cluster host from Atlas's **Connect → Drivers** string (the part after `@`). |
| `MONGO_USER` | `msn-app` | An Atlas database user. |
| `MONGO_PASSWD` | | That user's password. Never commit it. |

If any of the last three is missing, the server reports which ones. To load the CSV data into Atlas, set these variables and run:

```bash
python -m data.seed
```

Do not use `make seed` for this: it always loads the local database. Seeding overwrites any change made through the API to a record that is in a CSV, but leaves records created through the API alone. The live API shows the seeded data within 60 seconds, once its [cache](#caching) expires.

## Deploying the API to PythonAnywhere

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

### Automatic deploys

Merging to `master` deploys the API. After the Python and web page tests pass, the `deploy` job in [main.yml](.github/workflows/main.yml) runs [deploy.sh](deploy.sh), which pulls `master` on PythonAnywhere, installs any new packages and restarts the web app. It records the deployed commit in a `VERSION` file, and every answer from the API names it in the `X-App-Version` header. The job then waits, for up to two minutes, until the live API names the new commit, so a passing deploy means the new code is answering. Pull requests never deploy. To deploy again without a change, run the **Demo CI/CD** workflow on `master` from the **Actions** tab.

The job logs in to PythonAnywhere with an SSH key that is used only for deploys. To set it up, once, run this on your own computer:

```bash
ssh-keygen -t ed25519 -f ~/.ssh/msn_deploy -N "" -C "msn GitHub deploy"
ssh-copy-id -i ~/.ssh/msn_deploy.pub YOUR_PA_USERNAME@ssh.pythonanywhere.com  # asks for the PythonAnywhere password
ssh -i ~/.ssh/msn_deploy YOUR_PA_USERNAME@ssh.pythonanywhere.com echo ok      # must print "ok" without asking for a password
gh secret set PA_SSH_KEY --env pa_deploy < ~/.ssh/msn_deploy
```

The private key is stored only as the `PA_SSH_KEY` secret of the `pa_deploy` environment, under **Settings → Environments**. To revoke it, delete its line from `~/.ssh/authorized_keys` on PythonAnywhere.

### Deploying by hand

To deploy without GitHub, run this on your own computer. It asks for the PythonAnywhere password, unless your own SSH key is set up there:

```bash
./deploy.sh
```

It is set up for the project's own account; the top of the script lists the settings to change for another one. To do the same without the script, run `git pull` in the project folder on PythonAnywhere, then click **Reload** on the Web tab.

If a CSV file changed, load it into Atlas as well; see [Using MongoDB Atlas](#using-mongodb-atlas-cloud).

## Deploying the Web Page to GitHub Pages

This happens automatically. When a change to `frontend/` is merged to `master`, the [Deploy frontend](.github/workflows/deploy-frontend.yml) workflow tests, builds and publishes the page. To publish without a change, run the workflow from the repository's **Actions** tab.

The address of the API comes from the `VITE_API_URL` variable, under **Settings → Secrets and variables → Actions → Variables**.

## Planned Features

- Add endpoints to create, change and delete teams.
- Replace the sample states with full state and province data in MongoDB, and add endpoints for cities.

## Team

- Joseph Jiminian
- Jason Legarda
- Angel Perez
