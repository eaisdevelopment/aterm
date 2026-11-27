"""Run ATerm with ``python3 -m aterm``.

Version pins and the ``gi`` import are guarded by ``bootstrap_environment`` so
a missing PyGObject or typelib produces an actionable message instead of a raw
traceback. The GUI modules are imported only after those checks pass.
"""

import sys

from aterm.deps import bootstrap_environment


def main(argv: list[str] | None = None) -> int:
    code = bootstrap_environment()
    if code:
        return code
    from aterm.app import main as app_main

    return app_main(argv if argv is not None else sys.argv)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
