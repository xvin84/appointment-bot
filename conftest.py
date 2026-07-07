"""Provide dummy env so importing modules that build settings works without a .env."""
import os

os.environ.setdefault("BOT_TOKEN", "123456:test-token")
os.environ.setdefault("ADMIN_IDS", "1")
