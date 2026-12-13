
# Decision Log

## 1. Stack and Structure

I chose Python, FastAPI, SQLite, pytest and pandas because they
provide everything needed for the project without introducing
unnecessary complexity.

- **Python 3.9:** Already available in my development environment
  and familiar from previous academic projects.
- **FastAPI:** Provides request validation and an interactive
  Swagger interface for testing the API.
- **SQLite:** Provides persistent storage without requiring a
  separate database server.
- **pytest:** Used to verify business rules and data integrity.
- **pandas:** Used to clean and analyse the historical data.

I used Python's built-in `sqlite3` module instead of an ORM to
keep database operations and transactions straightforward.

The application is separated into two main layers:
`service.py` handles business rules and database operations,
while `main.py` handles API requests and responses. This makes
the business logic easier to test and maintain.

Approval paths are copied when a version is submitted, ensuring
that subsequent changes to a client's path do not affect
versions already undergoing approval.

Database constraints provide additional protection against
duplicate decisions, invalid references and inconsistent
version states.

## 2. Gaps and Conflicts

The brief contained several requirements that needed further
interpretation.

| Issue | Decision and reasoning |
|---|---|
| Cedar's early legal return | Legal reviewers can return a version before their stage is reached, but cannot approve it early. This allows legal concerns to stop the process without bypassing mandatory approvals. The exception is configurable per stage rather than hard-coded for Cedar. |
| Self-approval | Submission is rejected if the author is also an assigned approver. This prevents a version from becoming stuck at a stage its author cannot approve. An administrator must first update the approval path. |
| Draft permissions | Only consultants can create drafts, and only the author can edit or submit them. |
| Multiple drafts | Each report can have one draft at a time, with version numbers assigned by the server to avoid conflicts. |
| Superseded versions | Only versions currently undergoing approval are superseded. Approved and returned versions retain their original status and history. |
| Return reasons | Empty or whitespace-only reasons are rejected to ensure every return has a meaningful explanation. |
| Path changes | Only administrators can modify approval paths. Each path must contain at least one stage and reference existing users. |
| Read permissions | Report history is accessible without authentication, as the brief focuses primarily on controlling changes. |
| Seed data | The seed command recreates the database to provide a consistent starting point for testing. |
| Business days | Timestamps are evaluated in Riyadh time (UTC+3), with Friday and Saturday excluded. |

## 3. Repeated and Simultaneous Requests

All database changes are performed within transactions using
`BEGIN IMMEDIATE`. This ensures that competing write requests
cannot validate and modify the same outdated information.

If two different decisions arrive simultaneously, one is
processed first. The second checks the updated state and is
rejected with a 409 Conflict response. If an operation fails,
the transaction is rolled back to prevent partial updates.

A database uniqueness constraint provides an additional
safeguard against multiple decisions for the same stage.

For identical repeated decisions, I chose an idempotent approach:
the original decision is returned without creating another
record. Although the brief requires repeated decisions to be
rejected, I interpreted this as preventing duplicate execution
while allowing safe retries. Conflicting decisions are still
rejected.

Concurrency was tested using two threads with separate database
connections, repeated across 15 rounds.

## 4. Scope and Future Improvements

I prioritised the mandatory requirements and data integrity
within the suggested timebox. I did not build the optional
frontend, as Swagger provides a sufficient interface for
demonstrating and testing the service.

Real authentication, notifications, file uploads and PDF
export were also excluded in accordance with the brief.

With more time, I would prioritise:

- Additional automated tests for early legal returns, draft
  permissions and return reasons.
- Client-specific access permissions.
- Consistent retry handling across all operations.
- HTTP-level concurrency testing.
- PostgreSQL if the application needed to support a larger
  number of concurrent users.
- The process improvement recommended in the data analysis.

## 5. Known Issues

- The service trusts the supplied `X-User-Id` header and does
  not implement real authentication.
- Report history is not restricted by client.
- Repeated submissions return a conflict response, even if
  the original submission succeeded.
- Identical decision retries require an exact match of the
  reason text.
- Early legal returns have been tested manually but are not
  covered by automated tests.
- SQLite supports only one writer at a time, which limits
  scalability under heavier workloads.
- Swagger does not explicitly document all error responses.
- The historical analysis identifies associations rather
  than establishing a causal effect of the reminders.

## 6. AI Usage

I used Claude (Anthropic) as a development and learning
assistant, particularly when working with unfamiliar backend
concepts. It helped generate initial drafts of the application
code, automated tests, data analysis scripts and documentation.

I worked through the implementation incrementally, discussing
design alternatives, testing the API through Swagger, running
automated tests and checking the analysis against the original
dataset.

One suggestion I chose not to follow was upgrading to Python
3.13. I retained Python 3.9, which was already available in my
development environment, to avoid unnecessary setup complexity.

I also prioritised the required test scenarios to keep the
project within the suggested timebox rather than expanding
its scope.

My focus throughout the project was on understanding the
implementation, validating the generated outputs and making
technical decisions that aligned with the business requirements.
