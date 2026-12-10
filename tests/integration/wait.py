"""Block until every integration database accepts a query."""

from __future__ import annotations

import sys
import time

from tests.integration.backends import BACKENDS
from tidydiff._connection import wrap

PROBE = {"oracle": "SELECT 1 FROM dual"}


def main(timeout: float = 600) -> int:
    pending = {name for name in BACKENDS if name != "spark"}
    deadline = time.monotonic() + timeout
    while pending and time.monotonic() < deadline:
        for name in sorted(pending):
            try:
                conn = wrap(BACKENDS[name](), None)
                conn.fetch(PROBE.get(name, "SELECT 1"))
            except Exception as err:
                print(f"waiting for {name}: {type(err).__name__}", flush=True)
            else:
                print(f"{name} is ready", flush=True)
                pending.discard(name)
        if pending:
            time.sleep(5)
    if pending:
        print(f"gave up on: {', '.join(sorted(pending))}", file=sys.stderr)
    return 1 if pending else 0


if __name__ == "__main__":
    sys.exit(main())
