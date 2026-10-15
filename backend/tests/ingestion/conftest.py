"""Ingestion uses the suite's strict disposable SQL fixtures.

Provision scripts/test-data-up.sh and source its generated env first.
SQL setup failures are errors; pure ingestion tests do not request SQL fixtures.
"""
