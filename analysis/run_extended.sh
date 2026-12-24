#!/bin/sh
# Run with the project's virtual environment activated.
set -eu
cd "$(dirname "$0")/.."
export OMP_NUM_THREADS=1 VECLIB_MAXIMUM_THREADS=1 OPENBLAS_NUM_THREADS=1
if [ "$(uname -s)" = Darwin ]; then
    omp=$(python -c 'import pathlib, sklearn; print(pathlib.Path(sklearn.__file__).parent / ".dylibs")')
    if [ -f "$omp/libomp.dylib" ]; then
        export DYLD_FALLBACK_LIBRARY_PATH="$omp:${DYLD_FALLBACK_LIBRARY_PATH:-/usr/local/lib:/usr/lib}"
    fi
fi
case "${1:-}" in
    web) export IT_MARKET_VOTING=1; exec python salary_site/app.py ;;
    test) export IT_MARKET_FULL_TESTS=1; exec python -m coverage run -m unittest discover -s tests ;;
    *) exec python analysis/benchmark.py "$@" ;;
esac
