"""Connector for the college ERP (Student Information System + Assignment Portal).

``client``   — HTTP client for the college integration API (API key auth).
``importer`` — maps college records onto Kairos's academic tables (idempotent).
``sync``     — linking, per-person sync, change-feed processing, leases and the audit trail.
"""
