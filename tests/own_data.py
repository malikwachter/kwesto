"""Gives a test run its own data folder and settings, before config.py reads them. Without it config takes the default,
data/, and there may be a real save game in it. Which test file loads config first depends on which ones run and in what
order, so game_base and server_base both import this first. Not a test file itself."""
import atexit
import os
import shutil
import sys
import tempfile

if "config" in sys.modules:
    raise SystemExit("tests: config was loaded before own_data.py, it may point at the real data folder")
FOLDER = tempfile.mkdtemp()
os.environ.update(KW_DATA=FOLDER, KW_PASSWORD="test", KW_HA_TOKEN="haTest-0123456789-abcdefghijklmnop", KW_COOKIE_SECURE="0")
atexit.register(shutil.rmtree, FOLDER, ignore_errors=True)
