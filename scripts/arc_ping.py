"""Exit 0 if the ARC API answers GET /models with 200, else 1. Never prints the key.

Usage: python scripts/arc_ping.py [MODEL]   (default arc-glm-5.3-high)
"""
import os
import sys
import urllib.request
from pathlib import Path

root = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(root))
from mca.config import get_model  # noqa: E402
for line in (root / ".env").read_text().splitlines() if (root / ".env").exists() else []:
    if "=" in line and not line.lstrip().startswith("#"):
        k, v = line.split("=", 1)
        os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))
m = get_model(sys.argv[1] if len(sys.argv) > 1 else "arc-glm-5.3-high")
req = urllib.request.Request(m.base_url.rstrip("/") + "/models",
                             headers={"Authorization": "Bearer " + os.environ.get(m.api_key_env, "")})
try:
    sys.exit(0 if urllib.request.urlopen(req, timeout=20).status == 200 else 1)
except Exception:  # noqa: BLE001
    sys.exit(1)
