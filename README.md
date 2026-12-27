# Clyix Computer College Management System (CCMS 2.0)

CCMS 2.0 is the planned replacement for Clyix Computer College's existing PHP
application. It is intended to be a secure, server-rendered college management
platform for public course information, admissions, student services, finance,
academics and administration.

> **Project status:** This repository is currently empty apart from this project
> README. The Django application, migrations, tests and deployment files have not
> yet been implemented. Do not use this repository for college operations or
> accept payments through it.

## Functional reference and admission decision

The existing PHP application in
[`hillarysmokes/ccc`](https://github.com/hillarysmokes/ccc) is the functional
reference. Its source, MySQL schema, registration and admission tests, Paynow
service, settings, administrative routes and financial document generation were
reviewed before writing this project outline.

The PHP README and registration tests establish the current first-application
workflow: a new applicant pays a one-time **USD 10 deposit** before their first
course application is submitted. After Paynow verifies the payment, the system
credits the deposit to the course invoice, submits the application, approves
admission and creates the student's profile. The applicant is not enrolled until
the remaining balance is paid and intake capacity is available. A deposit does
not reserve a place, and subsequent applications on the same account do not incur
another first-course deposit.

An older Paynow configuration guide describes administrative review after payment;
this conflicts with the implemented and tested workflow. CCMS 2.0 should preserve
the tested automatic approval behavior for new first-course applications.
Administrative review and approval remain available for applications handled
through the existing administrative workflow. Applications for courses priced
below USD 10 require administrative resolution; they must not create a negative
invoice balance.

## Planned technology

- Python 3.12 or a newer version supported by the hosting provider.
- Django 5.x, Django ORM, Django Forms and server-rendered Django Templates.
- MySQL 8.0+ or a compatible MariaDB service using InnoDB.
- Bootstrap 5 and vanilla JavaScript.
- Gunicorn or the WSGI server required by the selected DirectAdmin Python
  application manager.
- ReportLab or WeasyPrint for PDFs.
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

These are planned capabilities, not claims that features are currently available.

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

The dashboard may manage non-secret integration settings, but it must never
display or replace the integration key. Consult
[Paynow](https://www.paynow.co.zw/),
[the merchant dashboard](https://dashboard.paynow.co.zw/) and
[official Paynow documentation](https://docs.paynow.co.zw/) before implementing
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

The test suite must cover access control, admissions, capacity, payment
verification and idempotency, ledger balances, corrections, reversals, document
ownership and academic workflows. CI and local development should use a real
MySQL-compatible test service rather than relying exclusively on SQLite.

No tests or production checks have been run for CCMS 2.0 because the application
has not yet been created. Do not describe the application as complete or
production-ready until its critical workflows, real merchant payment test,
restoration procedure and intended hosting deployment have been verified.

## Operations documentation

Before production use, add and maintain documentation for DirectAdmin setup,
environment configuration, migrations, static and private media storage,
database and media backups, restoration, HTTPS, Paynow reconciliation and
incident handling. Backups must be stored separately from the primary database
and restoration must be tested.
