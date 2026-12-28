# Clyix Computer College

Django application for the public course catalogue, student accounts, course
payments and super-admin management.

## Status

This is a development build, **not ready to accept live payments**. The new
student workflow creates a single USD 10 deposit invoice when a student selects
their first course. A verified payment is credited toward that course; access
starts only when its full price has been covered. Excess credit carries forward.
Pending courses can be changed when no payment attempt is unresolved.

Both Paynow and EcoCash sandbox use the existing invoice-payment attempt and
settlement system. Browser returns never confirm payments. Callbacks and status
checks verify the provider before settlement; duplicate confirmations do not
create a second payment or credit. Unknown outcomes require reconciliation.
The super-admin dashboard can request a provider status check, but outcomes
that cannot be verified automatically still require manual investigation.

Existing accounts and financial tables are retained. Legacy applicants or
students with an old deposit or application are blocked from the new selection
flow until their account is reviewed, to avoid charging a second deposit.
There is not yet a migration or administrative workflow to transfer those
legacy balances into the new credit ledger. Legacy Paynow callbacks remain
available for existing attempts.

The old admissions, academic, staff, reporting, communications and audit web
routes are disabled. Their database models and historical migrations are still
installed to preserve existing records; this is not yet a complete removal of
the legacy modules. EcoCash refunds and the corresponding credit reversals are
not implemented.

## Setup and safety

Install the existing requirements in a Python virtual environment, configure
the database and Django settings, and run migrations only after backing up and
verifying the target database:

```sh
python manage.py migrate
python manage.py createsuperuser
python manage.py runserver
```

New migrations add the student course ledger and a late-payment review flag;
they do not delete existing records. Keep backups and test migrations on a copy
of the production database first.

Paynow is disabled by default. Configure `PAYNOW_INTEGRATION_ID`,
`PAYNOW_INTEGRATION_KEY`, `PAYNOW_MODE`, `PAYNOW_CURRENCY`,
`PAYNOW_RETURN_URL`, and `PAYNOW_RESULT_URL`; `PAYNOW_DEPOSIT_ENABLED` enables
checkout. Live mode additionally requires `PAYNOW_LIVE_APPROVED`. A flag or a
mocked test is not a substitute for merchant approval and a successful
end-to-end provider test.

EcoCash checkout is restricted to the sandbox and disabled by default.
Configure `ECOCASH_ENABLED`, `ECOCASH_ENV`, `ECOCASH_BASE_URL`, merchant
credentials and the HTTPS `ECOCASH_NOTIFY_URL` in the server environment.
Production EcoCash is intentionally not enabled. Keep credentials outside
source control and never expose them in the browser.

Before any live launch, complete legacy-account reconciliation, implement and
verify refund/reversal handling, test concurrent payment and switching flows
on the production database engine, and perform real provider and operational
security testing.
