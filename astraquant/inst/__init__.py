"""Institutional layer for AstraQuant: security, audit, governance, data quality, independent risk control,
AI operations, execution intelligence, portfolio intelligence, strategy lab and reliability.

Everything here is persisted in one SQLite database (WAL mode) created by numbered SQL migrations in
astraquant/inst/migrations. The database and all secrets live in ASTRA_DATA_DIR, which defaults to
%LOCALAPPDATA%/AstraQuant - deliberately outside the OneDrive-synced project folder.
"""
