# Development guide

## Current status

CCMS is an in-progress Django application, not a production deployment. The
implemented areas and known gaps are listed in [README.md](./README.md).
Paynow checkout and server-side payment verification are unavailable, so the
first-application deposit requirement remains fail-closed.

## Local setup

Use Python 3.12 or later and a virtual environment. The `mysqlclient` package
may need the platform's C compiler and MySQL/MariaDB development headers even
when running SQLite locally.

```bash
python3 -m venv .venv
.venv/bin/python -m pip install --upgrade pip
.venv/bin/pip install -r requirements.txt
```

Set local environment variables to use a new SQLite database at a path outside
the checkout. These settings override values from an existing `.env` file;
never use a production database for local development.

```bash
export DEBUG=True
export SECRET_KEY=local-development-only
export ALLOWED_HOSTS=localhost,127.0.0.1
export DB_ENGINE=django.db.backends.sqlite3
export DB_NAME=/tmp/ccms-development.sqlite3
.venv/bin/python manage.py migrate
.venv/bin/python manage.py setup_roles
.venv/bin/python manage.py createsuperuser
.venv/bin/python manage.py runserver
```

Change `DB_NAME` to another absolute path if `/tmp` is not appropriate for
your environment. Confirm the value before running any command that writes
data.

## Demo data

The optional `seed_demo_data` command is intended for a dedicated development
database, never a production database. It requires `DEBUG=True`, an explicit
opt-in, the exact target database name or path, and a password supplied through
the environment. For example, after configuring `DB_NAME` above and running
migrations:

```bash
export CCMS_ALLOW_DEMO_DATA=1
export CCMS_DEMO_ALLOWED_DATABASE="$DB_NAME"
read -rs -p 'Choose a demo-only student password: ' CCMS_DEMO_PASSWORD
printf '\n'
export CCMS_DEMO_PASSWORD
.venv/bin/python manage.py seed_demo_data
unset CCMS_DEMO_PASSWORD CCMS_ALLOW_DEMO_DATA CCMS_DEMO_ALLOWED_DATABASE
```

The username is `tendai.demo`. The command does not print, reset or overwrite
an existing password. Use a throwaway password and only enter it over a trusted
connection; the development server does not provide HTTPS.

The command creates five published courses and January/April 2027 intakes.
Physical, online and hybrid choices are represented as separate intakes;
course duration in days is an approximation of 30 days per month. Course codes
are recorded in descriptions because the course model has no code field.
Use `--year 2028` (or another year) for future intake dates. Intakes already
created, existing demo courses and the applicant's draft are not overwritten.
Name, username or intake-code conflicts cause the command to stop without
changing data. It refuses to attach the demo user to privileged groups.

The existing models do not have an academic-year record, nationality, a
separate registration-fee field or a draft `Application` status. The command
therefore creates a `RegistrationDraft` for Computer Literacy's online January
intake, not a submitted application, student profile, invoice or payment.
Only one editable registration draft per account is supported; choosing
another course changes that draft rather than creating a second draft. Select
a course on the public catalogue and use **Apply for this course** to load its
intakes.

Sign in and use **My applications** to continue the draft or view the empty
invoice list. The student dashboard becomes available after admission; a staff
user can inspect the unsubmitted draft in Django admin under **Registration
drafts**, but it is not in the submitted-application review queue. First
submission remains blocked until server-side Paynow deposit verification is
implemented. Saving a valid first draft records a one-time unpaid USD 10
deposit charge, shown on the application and invoice pages; an existing
seeded draft receives the charge when saved through the form. Paynow checkout,
verification and tuition crediting are not implemented. No payment, credit or
approval is simulated.

Submitting a valid first application opens a deposit checkout information
page while preserving the draft; it does not submit the application or start
a Paynow transaction. Supporting documents must be uploaded after payment
verification, when the application is finally submitted.

To keep demo data separate, use a dedicated database and preserve a backup
before seeding. No automated cleanup command is provided: records may acquire
real changes or references after creation, so deleting them by name is unsafe.

## Validation

```bash
.venv/bin/python manage.py check
.venv/bin/python manage.py makemigrations --check --dry-run
.venv/bin/python manage.py test
```

Tests use Django's isolated test database. They do not validate a live
Paynow merchant account, production email delivery, MySQL/MariaDB, or the
production hosting configuration.

## Data and migrations

Schema changes must use additive Django migrations. Before applying migrations
to any database with real records, make a verified backup, review the proposed
migration plan, and test the migration and restoration procedure against a
separate copy. Do not run `flush`, delete a database, reset migrations, or
replace an existing database with an empty one.

The legacy student-active migration maps inactive records to `suspended` to
preserve their status. Review its impact on a copy of the target database
before any deployment.

## Security and integrations

- Never commit `.env`, database files, private uploads, logs, or backups.
- Keep private application documents outside the public static/media tree and
  serve them only through authorization-checked views.
- For production, configure a strong secret, `DEBUG=False`, exact allowed
  hosts, HTTPS, secure cookies, SMTP credentials and appropriate storage
  permissions. Keep secrets in the hosting provider's environment settings.
- `setup_roles` is additive and idempotent; run it only after reviewing the
  permissions for the target deployment.
- Do not enable or simulate Paynow confirmation. Implement the gateway only
  against current official documentation, with persisted payment references,
  server-side status verification, idempotent callbacks/polling, reconciliation
  and merchant sandbox tests.
- Automated account emails use Django's configured email backend. Use the
  console backend for development and a secured SMTP configuration for
  production.

See [OPERATIONS.md](./OPERATIONS.md) for backup, restoration and deployment
readiness guidance.
