# Kitroom

[![CI](https://github.com/vovaddk/kitroom/actions/workflows/ci.yml/badge.svg)](https://github.com/vovaddk/kitroom/actions/workflows/ci.yml)

Equipment and service desk for the IT team of a company of 50 to 500 people. It answers four
questions: what do we have, who has it, what is broken, and what does a leaving person still have to
return.

Django, Django REST Framework, PostgreSQL, Vue 3 and TypeScript. The interface is in English and
Ukrainian, works on a phone and with the keyboard, in light and dark colours.

![The desk: what needs attention today](docs/pictures/desk.png)

All people, companies and data in this repository are invented.

## What it does

- **Equipment.** Inventory number, serial number, model, place, warranty and state. Labels with a QR
  code for the printer. The camera of a phone reads the label and opens the card.
- **Hand-over with two signatures.** IT hands a thing over, the employee confirms it. On the way
  back both sides confirm again.
- **History that nobody can edit.** Every step is a new line. The present state can be checked
  against the lines at any time, for one thing or for all.
- **Leaving.** A list of everything a person has to return. It can be finished only when the list is
  empty. Access ends after the last day in any case, also when something was not returned.
- **Requests.** Problems and wishes, with answers, files, internal notes for IT and deadlines that
  know working hours, holidays and time zones.
- **Stocktake.** Scan what is on the shelf, see what is missing or does not belong, print the act.
- **CSV import** that shows the exact bad lines before anything is saved.
- **Reports.** Warranty that ends soon, models that break often, overdue requests.

| | |
| --- | --- |
| ![A thing and its history](docs/pictures/asset-dark.png) | ![A request with deadlines](docs/pictures/request.png) |
| ![A leaving person](docs/pictures/leaving.png) | ![The act of a stocktake](docs/pictures/stocktake-act.png) |
| ![Signing on a phone, in Ukrainian](docs/pictures/phone-sign.png) | ![A new request on a phone](docs/pictures/phone-request.png) |

## Try it

You need [uv](https://docs.astral.sh/uv/), Node 22.12 or newer and PostgreSQL. Create an empty
database (the role may create databases because the tests need their own one):

```sh
psql -U postgres -c "CREATE ROLE kitroom LOGIN CREATEDB PASSWORD 'kitroom'"
psql -U postgres -c "CREATE DATABASE kitroom OWNER kitroom"
```

Copy `.env.example` to `.env`. Then build the interface, fill the database and start the server:

```sh
cd frontend
npm ci
npm run build
cd ../backend
uv sync
uv run python manage.py seed_demo
uv run python manage.py serve
```

Open <http://localhost:8000>. The password of all accounts is `demo-kitroom-2026`:

| Account | Role | Sees |
| --- | --- | --- |
| `employee@halda.example` | Employee | Only their own things and requests |
| `technician@halda.example` | IT specialist | Everything, does the daily work |
| `manager@halda.example` | Manager | The same, and roles, access, writing off, settings |
| `auditor@halda.example` | Auditor | Everything, changes nothing |

Letters and repeating jobs are done by a second process. Without a mail server the letters are only
written to its log, so nothing leaves your computer:

```sh
uv run python manage.py worker
```

To work on the interface, run `npm run dev` in `frontend`. It passes `/api` on to port 8000.

## How the promises are kept

**One thing cannot be with two people.** A partial unique index in PostgreSQL allows one open
hand-over for each thing. The code also locks the thing first, so the second specialist gets a clear
answer and not an error. A test hands over the same thing from many connections at once.

**The history cannot be changed.** Triggers refuse `UPDATE`, `DELETE` and `TRUNCATE` on the
movements. The state of a thing can only change together with a new movement, and only by an allowed
step: the database checks both. `manage.py check_ledger` replays everything and compares.

**Nobody forgets the access check.** Every view has to name who may call it. A view without this rule
is closed for everybody. A test walks all addresses of the API with every role, and fails when an
address is not in its table. Things of other people answer 404, not 403, so nobody learns that they
exist.

**Internal notes stay internal.** They are filtered out in the database query, together with their
files. The test puts a secret word into them and looks for it in every answer an employee can get.

**Ending access ends everything:** open sessions, API keys and unused invitations that the person
sent. The manager also sees who came in by the links of this person. A new password does the same,
except for the session in which it was changed.

**Interface and API cannot drift apart.** The TypeScript types are generated from
`backend/openapi.yaml`. One test compares this file with the code, another one compares the real
answers of the server with it, and CI compares it with the types.

## Speed

With 40,230 things, 176,596 movements and 30,119 requests, measured on one computer through the whole
application without the network (40 calls each, one after another):

| | Median | 95 % are faster than | SQL queries |
| --- | ---: | ---: | ---: |
| First page of the equipment | 17 ms | 23 ms | 4 |
| Search by a part of the serial number | 14 ms | 18 ms | 6 |
| Search by model and person | 27 ms | 30 ms | 8 |
| History of a thing | 19 ms | 24 ms | 5 |
| Overdue requests | 19 ms | 23 ms | 4 |
| Models that break often | 64 ms | 80 ms | 5 |
| Page 400 of the equipment | 99 ms | 151 ms | 4 |

A test opens every list with few and with many rows and fails when the number of queries grows. All
numbers and how to repeat them: [docs/performance.md](docs/performance.md).

## Checks

```sh
cd backend
uv run ruff check .
uv run ruff format --check .
uv run mypy
uv run pytest -n 4

cd ../frontend
npm run api:check
npm run lint
npm run types
npm test
npm run build
npx playwright install chromium firefox webkit
npm run e2e
```

The backend tests need PostgreSQL. Without it they fail, they are never skipped. The browser tests
start their own server and **delete everything** in the database of `E2E_DATABASE_URL`, so give them
an empty one.

## What is not covered

- The owner of the database can switch triggers off. The history protects from mistakes and from the
  application, not from the administrator of PostgreSQL.
- Working hours cannot go over midnight, so there are no night shifts.
- Files are checked by content, size and number, but not for viruses. Photos keep their metadata,
  for example the place where they were taken.
- No sign-in through a company account (SAML, OpenID Connect) and no second factor.
- The camera is tested in Chromium with a recorded picture of a label, not on real phones. Printed
  labels were not tested on paper.
- Sending through a real mail server and running behind a real reverse proxy were not tested.

## License

[MIT](LICENSE)
