# Clyix Computer College Management System (CCMS 2.0)

CCMS 2.0 is the planned replacement for Clyix Computer College's existing PHP
application. It is intended to be a secure, server-rendered college management
platform for public course information, admissions, student services, finance,
academics and administration.

> **Project status:** This repository contains a working development build, but
> it is not production-ready. Paynow checkout and server-side payment
> verification are not implemented. First-time applicants are deliberately
> prevented from submitting without the required verified USD 10 deposit; their
> registration details remain saved as a draft. Saving a valid first draft
> records an unpaid USD 10 deposit charge, but it cannot yet be paid or
> credited to tuition. Do not use this build for college operations or accept
> live payments.

## Functional reference and admission decision

The legacy PHP application is maintained separately in
[`hillarysmokes/ccc`](https://github.com/hillarysmokes/ccc). Its source is not
included in this checkout; the behavioral requirements below are retained as
the migration reference. Validate any future Paynow port against the legacy
implementation and current official Paynow documentation.

The supplied migration requirements describe a one-time **USD 10 deposit**
before an applicant's first course application. The deposit should be credited
to tuition, should not reserve an intake place, and should not be charged again
for later applications from the same account. The legacy application's source
and tests are not included in this checkout; confirm its approval and payment
rules before treating this outline as verified behavior. A course priced below
USD 10 requires an explicit business decision and must not create a negative
invoice balance.

The current Django build uses staff review for applications and does not
automatically approve an applicant after payment. The required deposit
verification is not implemented, so first-time application submission remains
blocked.

## Planned technology

- Python 3.12 or a newer version supported by the hosting provider.
- Django 5.x, Django ORM, Django Forms and server-rendered Django Templates.
- MySQL 8.0+ or a compatible MariaDB service using InnoDB.
- Bootstrap 5 and vanilla JavaScript.
- Gunicorn or the WSGI server required by the selected DirectAdmin Python
  application manager.
- ReportLab for PDFs.
- Paynow Zimbabwe, using its current official integration documentation.

The intended deployment is a Django monolith on DirectAdmin shared hosting.
Docker is optional for development and is not a production requirement.

## Planned capabilities

- Public college website, published courses and categories, intakes, timetable,
  announcements and online registration.
- Administrator, staff and student accounts with role permissions and
  student-owned-record access restrictions.
- Registration drafts, applications, admission decisions, capacity enforcement,
  waiting lists and enrolments.
- Invoices and an auditable payment ledger, including Paynow, manual payments,
  partial payments, corrections and reversals.
- Student portal, academic records, attendance, assessments and certificates.
- Secure invoice, receipt and certificate PDFs; administrative reports, settings
  and audit history.

The development build currently includes the public website and catalog,
account registration and password reset, resumable application drafts,
admissions review, student profiles, private supporting-document downloads,
manual invoices and payment/reversal records, PDF invoices and receipts,
attendance and assessment grades, completion certificates, staff profiles,
notifications, CSV reports and a restricted audit-log view. Features listed
above that are not described in this paragraph remain planned or incomplete.

An accepted application with a positive course fee creates an issued tuition
invoice. Enrollment is created only after its balance is paid and capacity is
checked transactionally. First-time applications remain blocked pending the
USD 10 verified deposit workflow. A course priced below USD 10 must not be
auto-credited into a negative invoice.

## Financial and Paynow requirements

The implementation must use decimal database values for money and derive invoice
balances from saved ledger records. Payments must be verified server-side with
Paynow; a browser return URL alone must never confirm a payment. Verification and
callbacks must be idempotent. Uncertain attempts remain blocked for reconciliation
and must not be treated as successful or retried in a way that could duplicate a
charge. Enrolment must enforce intake capacity transactionally.

Paynow deposits must be disabled by default. The integration key must remain
server-side and must never be displayed in the dashboard. Live mode requires an
explicit server-side approval flag and a successful real merchant test; mocked
tests alone do not establish production readiness.

Planned environment settings:

| Variable | Purpose | Safe initial value |
| --- | --- | --- |
| `PAYNOW_INTEGRATION_ID` | Merchant integration ID | Empty |
| `PAYNOW_INTEGRATION_KEY` | Server-side merchant secret | Empty |
| `PAYNOW_MODE` | Paynow test or live mode | `test` |
| `PAYNOW_CURRENCY` | Payment currency | `USD` |
| `PAYNOW_RETURN_URL` | Browser return URL | Empty |
| `PAYNOW_RESULT_URL` | Server result URL | Empty |
| `PAYNOW_DEPOSIT_ENABLED` | Allow new deposit attempts | `false` |
| `PAYNOW_LIVE_APPROVED` | Server-side live-mode approval | `false` |

Any future settings UI may manage non-secret integration settings, but it must
never display or replace the integration key. The current checkout has no
Paynow gateway implementation; no browser return or manually submitted status
can confirm a payment. Consult
[Paynow](https://www.paynow.co.zw/),
[the merchant dashboard](https://dashboard.paynow.co.zw/) and
[official Paynow documentation](https://developers.paynow.co.zw/docs/paynow/quickstart/) before implementing
or deploying the integration. Do not infer API, callback or verification behavior
from this outline.

## Intended project layout

The final layout may evolve as implementation proceeds, while keeping application
responsibilities separate:

```text
ccms/
├── manage.py
├── passenger_wsgi.py
├── requirements.txt
├── .env.example
├── config/
├── apps/
│   ├── core/ accounts/ website/ courses/ admissions/ students/
│   ├── academics/ finance/ payments/ staff/ communications/
│   ├── reports/ documents/ audit/
├── templates/
├── static/
├── media/
├── scripts/
├── tests/
└── docs/
```

Private uploads, database credentials, logs and backups must be kept outside the
public document root. The actual DirectAdmin startup-file and WSGI requirements
must be confirmed for the chosen hosting provider before deployment.

## Development roadmap

1. Foundation: Django configuration, MySQL, authentication, permissions, core
   models, templates and migrations.
2. Public site: homepage, college information, courses, intakes, announcements
   and contact.
3. Admissions: student accounts, registration drafts, applications, review,
   capacity and waiting lists.
4. Finance: invoices, ledger, Paynow, reconciliation, manual payments and PDFs.
5. Student portal and notifications.
6. Academics: attendance, assessments and certificates.
7. Administration, staff, reporting, settings and audit.
8. Production readiness: MySQL testing, security review, real Paynow merchant
   testing, backup/restore exercises and DirectAdmin deployment.

## Testing and release readiness

Run the local suite with `.venv/bin/python manage.py test`. It covers public
routes, account and admissions access, the first-deposit submission gate,
capacity, manual ledger posting and reversals, invoice/receipt PDFs, academic
workflows, certificates, staff permissions, notifications, CSV exports and
audit access. These tests currently use SQLite; MySQL/MariaDB behavior and a
real merchant transaction have not been validated.

Do not describe the application as complete or production-ready until Paynow
server-side verification and idempotency, live merchant testing, MySQL
validation, restoration exercises and the intended hosting deployment have
been verified.

## Operations documentation

See [DEVELOPMENT.md](./DEVELOPMENT.md) for current implementation and test
status and [OPERATIONS.md](./OPERATIONS.md) for safe local setup, migrations,
backups and the outstanding deployment requirements. Backups must be stored
separately from the primary database and restoration must be tested.
