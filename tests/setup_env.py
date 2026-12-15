"""Imported first by every test: a fresh data folder and an empty config, so tests never touch real quiz data."""
import atexit
import os
import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = Path(tempfile.mkdtemp(prefix="arch-quiz-test-"))
atexit.register(shutil.rmtree, DATA)
os.environ["ARCH_QUIZ_DIR"] = str(DATA)
os.environ["ARCH_QUIZ_CONFIG"] = str(DATA / "config.json")
sys.path.insert(0, str(ROOT))
