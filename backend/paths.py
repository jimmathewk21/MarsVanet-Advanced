"""Paths shared by the local application's server, storage and mobility."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FRONTEND = ROOT / 'frontend'
SETTINGS_PATH = ROOT / 'config' / 'controller_settings.json'
PROFILE_DB = ROOT / 'data' / 'trust_profiles.sqlite3'
SUMO_DIR = ROOT / 'simulation' / 'sumo'
