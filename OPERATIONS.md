# Operations and deployment readiness

## Current production blockers

This checkout is not ready for live college operations. Invoice checkout for
Paynow and EcoCash is implemented, but the provider integrations have not been
validated against live merchant accounts. MySQL/MariaDB, production SMTP,
private-media hosting, and the target hosting provider have not been
validated. Do not configure live payments or point the application at a
production database.

## Protect local data and secrets

- Keep `.env`, database files, private uploads, logs, and backups out of source
  control. `.gitignore` prevents new additions but does not remove files
  already tracked in Git; review the index before committing or pushing.
- Never open or print credentials to diagnose configuration. Use the hosting
  provider's protected environment configuration for production secrets.
- Keep private supporting documents outside `MEDIA_ROOT`; `PRIVATE_MEDIA_ROOT`
  must be a separate path and only authorized application views should serve
  those files.
- Use restrictive OS permissions for the application user, database
  credentials, private media, and backup directories.

## Database migrations

1. Confirm the target database and environment before running any management
   command that writes data.
2. Take a separate backup and verify it can be read.
3. Test migrations on a restored copy and review `showmigrations` and
   `migrate --plan`.
4. Schedule the deployment, apply migrations, run checks, and exercise core
   workflows.
5. Keep the prior backup until a separate restore test succeeds.

Never use `flush`, delete a database, reset migrations, or run a migration
against an unverified database path. For SQLite, create a backup with the
SQLite backup command rather than copying a database while it is being
written:

```bash
sqlite3 /absolute/path/to/ccms.sqlite3 ".backup /secure/backups/ccms-backup.sqlite3"
```

For MySQL/MariaDB, use a protected shell and a database account restricted to
the required database. `mysqldump --single-transaction` is appropriate for
transactional tables; include schema objects required by the deployment and
keep the output in a restricted backup directory. Let the client prompt for
the password; do not put it in command arguments.

Restore into a new, isolated database or a new SQLite file. Verify the
restored data and run application checks there before considering recovery
complete. Do not overwrite the source database as part of a restore test.
Back up private uploads separately and test that their references still work
with the restored database.

## Production configuration checklist

- Set `DEBUG=False`, a unique strong `SECRET_KEY`, and exact `ALLOWED_HOSTS`.
- Use a supported MySQL/MariaDB service with a dedicated account, UTF-8
  (`utf8mb4`), and backups. Run deployment checks against the actual
  environment.
- Configure HTTPS, secure cookies, proxy/host handling, process supervision,
  static-file collection/serving and private-media permissions for the chosen
  host. Review `python manage.py check --deploy`.
- Configure SMTP with a dedicated credential and test account registration,
  password reset, and notification email delivery.
- Keep `ECOCASH_ENABLED=false` until EcoCash sandbox access is enabled, the
  issued Basic Auth credentials and merchant values are installed as protected
  environment variables, and whitelisted Econet test numbers are configured
  in the EcoCash portal. The integration currently enables only the documented
  sandbox base URL.
- Set `ECOCASH_NOTIFY_URL` to the public HTTPS base URL for
  `/payments/ecocash/notify/`; CCMS appends a per-attempt identifier. Callback
  bodies are treated only as signals. CCMS confirms payment by querying the
  EcoCash status endpoint with server-side credentials before allocating funds.
  The published API reference does not specify callback authentication; confirm
  any required provider-side callback verification with EcoCash before
  production.
- Test the EcoCash PIN scenarios, duplicate correlators, timeout recovery,
  callback retries, transaction lookup, and invoice reconciliation in the
  sandbox. An HTTP 200 charge response alone does not credit an invoice.
- Review application roles and run `python manage.py setup_roles` only after
  verifying the deployment database and intended permissions.
- Monitor application errors and audit events without logging passwords,
  payment credentials, or private document contents.
- Rehearse database and private-media backup restoration before launch.
- Keep Paynow disabled until its server-side verification, idempotency,
  reconciliation, and merchant sandbox tests are complete. Existing Paynow
  first-application deposit behavior remains separate from invoice checkout.

No DirectAdmin or other production-host installation has been validated by
this development guide.
