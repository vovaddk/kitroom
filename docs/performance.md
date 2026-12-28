# Speed

Measured on 27 December 2026 with `manage.py benchmark`.

- **Data:** 40,230 things, 176,596 movements, 30,119 requests, 545 people. All of it is invented.
- **Computer:** one Windows 11 computer with PostgreSQL 19.0 and Python 3.14.10 on the same machine.
  Other programs were running, so the numbers are not a laboratory result.
- **What is measured:** the whole application, from the request to the finished JSON, 40 times for
  each address, one request after another.
- **What is not measured:** the network, the browser, and many people at the same time.

| What | Median, ms | 95 %, ms | Database queries |
|---|---:|---:|---:|
| Equipment, first page | 17 | 23 | 4 |
| Equipment, page 400 | 99 | 151 | 4 |
| Equipment, only issued | 54 | 63 | 4 |
| Search by a part of a serial number | 14 | 18 | 6 |
| Search by model and person | 27 | 30 | 8 |
| Search that finds nothing | 10 | 12 | 5 |
| One thing by its label | 13 | 14 | 5 |
| Its history | 19 | 24 | 5 |
| Hand-overs, first page | 27 | 32 | 4 |
| People, first page | 13 | 16 | 4 |
| Requests, first page | 22 | 25 | 4 |
| Requests, overdue | 19 | 23 | 4 |
| Requests, search in the title | 21 | 26 | 4 |
| One request | 16 | 19 | 7 |
| Start page numbers | 26 | 29 | 9 |
| Warranty ends in 90 days | 18 | 19 | 4 |
| Models that break often | 64 | 80 | 5 |
| Own equipment | 23 | 27 | 4 |
| Own requests | 18 | 22 | 4 |

The slowest address is page 400 of a list. PostgreSQL has to walk past the 39,900 rows before it.
People search and filter instead of turning 400 pages, so the lists keep plain page numbers.

## Measure it yourself

Use an own empty database, because the command writes a lot of invented data into it:

```sh
cd backend
uv run python manage.py seed_demo
uv run python manage.py benchmark
uv run python manage.py check_ledger
```

`--assets`, `--people`, `--tickets` and `--runs` change the size. The last command replays all
movements and compares them with the present state.

## Why it does not get slow by accident

`backend/tests/test_queries.py` opens every list with few and with many rows, and fails when the
number of database queries grows with the rows.
