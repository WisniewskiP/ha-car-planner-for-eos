#!/bin/sh
# Run the tests in Docker (Git Bash). Extra arguments go to pytest.
cd "$(dirname "$0")" && MSYS_NO_PATHCONV=1 docker run --rm -v "$(pwd -W 2>/dev/null || pwd):/src" trip-planner-test \
  timeout ${TEST_TIMEOUT:-110} python -m pytest -q -p no:cacheprovider -o faulthandler_timeout=30 "$@"
