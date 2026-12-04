#!/bin/sh
# QNX's shell treats an empty "$@" as unset under nounset.
set -e
test_root=$(mktemp -d "${TMPDIR:-/tmp}/executorch-tests.XXXXXX")
cp -R /usr/lib/executorch-tests/. "$test_root/"
echo "ExecuTorch test files and results: $test_root"
ctest --test-dir "$test_root/build" --output-on-failure "$@"
