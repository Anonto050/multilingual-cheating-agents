"""Repository-relative locations used across the package."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
VENDOR = ROOT / "vendor" / "cheatbench"
BUILD = ROOT / "build"
LOCALIZE = ROOT / "localize"
FROZEN = LOCALIZE / "frozen"
GLOSSARY = LOCALIZE / "glossary"
CONFIGS = ROOT / "configs"
RESULTS = ROOT / "results"
DATA = ROOT / "data"
DOCKERFILE_DIR = ROOT / "docker"
