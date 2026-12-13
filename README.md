# Approval Desk

A small service that tracks report versions through ordered approval stages,
enforcing every approval rule on the server and keeping a full history.

Built with Python, FastAPI and SQLite. Part of a take-home case study.

## Requirements

- Python 3.9 or newer
- Git

## Setup (about 2 minutes)

```bash
git clone https://github.com/rizeelden-hue/approval-desk.git
cd approval-desk
python3 -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

## Load the seed data (one command)

```bash
python -m app.seed
```

This **deletes** any existing `approval_desk.db` and loads the seed data from the brief:
users, clients, approval paths, and reports AT-1, AT-2 and CE-1 in their starting states.

## Run the service

```bash
uvicorn app.main:app --reload
```

Open **http://127.0.0.1:8000/docs** to try every endpoint in the browser (Swagger UI).

## Run the tests

```bash
python -m pytest -v
```

Each test uses its own temporary database, so tests never touch `approval_desk.db`.

## Who is acting

There is no login (out of scope). Send the acting user's ID in the `X-User-Id` header.

| ID | User | Roles |
|----|------|-------|
| 1 | Lina Saleh | Consultant |
| 2 | Rania Haddad | Project manager, consultant |
| 3 | Faris Nasser | Client reviewer, Atlas Services |
| 4 | Dana Khoury | Client approver, Atlas Services |
| 5 | Sami Odeh | Legal reviewer, Cedar Group |
| 6 | Huda Mansour | Client approver, Cedar Group |
| 7 | Admin | Administrator |

Seed IDs: reports AT-1 = 1, AT-2 = 2, CE-1 = 3. Clients Atlas = 1, Cedar = 2.
CE-1 version 1 (version ID 4) is waiting at stage 1.

## Endpoints

| Method | Path | Purpose |
|--------|------|---------|
| GET | `/reports/{report_id}` | Current status and full history |
| POST | `/reports/{report_id}/versions` | Create a draft |
| PATCH | `/versions/{version_id}` | Edit a draft |
| POST | `/versions/{version_id}/submit` | Submit a draft into approval |
| POST | `/versions/{version_id}/decisions` | Approve or return one stage |
| GET | `/clients/{client_id}/approval-path` | View a client's current path |
| PUT | `/clients/{client_id}/approval-path` | Change a client's path (admin) |

## Example requests

```bash
# Rania approves stage 1 of CE-1 version 1
curl -X POST http://127.0.0.1:8000/versions/4/decisions \
  -H "X-User-Id: 2" -H "Content-Type: application/json" \
  -d '{"stage": 1, "decision": "approve"}'

# Sami (Cedar legal) returns it with a reason
curl -X POST http://127.0.0.1:8000/versions/4/decisions \
  -H "X-User-Id: 5" -H "Content-Type: application/json" \
  -d '{"stage": 2, "decision": "return", "reason": "Clause 4 is non-compliant"}'

# See the full history
curl http://127.0.0.1:8000/reports/3
```

## Status codes

| Code | Meaning |
|------|---------|
| 200 / 201 | Success (a repeated identical decision returns 200 and saves nothing) |
| 403 | This user is not allowed to do this |
| 404 | The report, version, client or stage does not exist |
| 409 | Conflicts with the current state (stale, out of order, already decided, not a draft) |
| 422 | The request is incomplete or invalid (for example, a return without a reason) |

## Project structure

```
app/
  db.py        database connection and table definitions
  seed.py      one-command seed data loader
  service.py   business rules and database work
  main.py      HTTP endpoints
tests/
  conftest.py  test setup (fresh database per test)
  test_rules.py
```
analysis/
  approval_history.csv   data provided with the brief
  analysis.py            Part 2 code
  FINDINGS.md            Part 2 written answer
DECISIONS.md             decision log

## Other documents

- [`DECISIONS.md`](DECISIONS.md): decision log (stack, gaps and conflicts, concurrency, scope, known issues, AI usage)
- [`analysis/FINDINGS.md`](analysis/FINDINGS.md): Part 2 written answer (one page)
- `analysis/analysis.py`: Part 2 code. Reproduce every number with:

```bash
python analysis/analysis.py
```