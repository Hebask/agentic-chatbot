# Data handling

## Local records

SQLite stores account details, password hashes, chat messages, tasks, and notes. A valid bearer token grants access to the associated account's records. Keep the SQLite file, its backups, the signing key, and bearer tokens private. The example deployment binds the API to loopback and keeps the database in a named Docker volume.

Each installation needs its own JWT signing key. Retain it across restarts when current sessions should remain valid. Rotating the key requires current clients to sign in again.

## Provider data

The chat route sends the user's message, recent conversation context, available function definitions, and any selected tool results to the configured model endpoint. The adapter requests `store: false` and supplies the items needed to continue the response. Provider retention policies still apply. Task and note API routes operate against local data. Review the provider's data controls before using private information. Use synthetic data in demos, tests, and issue reports.

## Upgrading an existing database

Back up the SQLite database and verify that the backup restores before upgrading an existing installation. Start the new application with the same persistent database path. The startup migration adds ownership fields to existing conversation, task, and note tables. Pre-upgrade rows without a known owner remain stored with no owner and stay outside account-facing queries.

If legacy records need recovery, have the database administrator verify original ownership and plan an offline migration against a copy. A conversation's messages follow the conversation's owner. The public API creates new records with the authenticated account as owner.
