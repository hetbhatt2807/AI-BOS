# Database backup and restore

Do this before deploying a schema migration. Stop the Flask process first so the SQLite file is closed and stable. Store backups outside the Git workspace and restrict access because they may contain customer and transaction data.

## SQLite

Stop the app with `Ctrl+C` in its terminal first. PowerShell example (run from the project directory; choose a protected backup location):

```powershell
$backupFile = Join-Path $env:LOCALAPPDATA ("AI-BOS-backups\pharmacy-{0}.db" -f (Get-Date -Format 'yyyyMMdd-HHmmss'))
New-Item -ItemType Directory -Force -Path (Split-Path $backupFile) | Out-Null
Copy-Item -LiteralPath .\pharmacy.db -Destination $backupFile
```

Before restoring, stop the application, preserve the current file under a different name, then copy the selected backup to `pharmacy.db`. Confirm the selected path and backup timestamp before replacing a database. Keep the backup until the application and its records are validated.

The application can use PostgreSQL through `DATABASE_URL`; use the organization's approved `pg_dump`/restore process for that deployment and retain database, extension, and role metadata as required.

## Migration verification

Use a copy of the backup in a disposable environment first. Apply the application startup migrations to that copy, run the tests and workflow checks, then inspect record counts, tenant ownership, batches, and sales totals before scheduling production rollout. Startup migration changes are additive; rollback by restoring the verified pre-migration backup rather than deleting columns by hand.
