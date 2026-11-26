"""Split a translation bundle (sections `@@@ <relpath>`) into files under its directory."""
import sys
from pathlib import Path

for bundle in map(Path, sys.argv[1:]):
    cur, buf = None, []
    def flush():
        if cur:
            p = bundle.parent / cur
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text("\n".join(buf).strip("\n") + "\n", encoding="utf-8")
    for line in bundle.read_text(encoding="utf-8").split("\n"):
        if line.startswith("@@@ "):
            flush()
            cur, buf = line[4:].strip(), []
        else:
            buf.append(line)
    flush()
    print(bundle.name, "split")
