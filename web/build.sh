#!/bin/sh
# Assemble the Pages site in _site: the pages, and the package's wheel for
# them to load.  Preview with: python3 -m http.server -d _site
set -eu
cd "$(dirname "$0")/.."
rm -rf _site
uv build --wheel --out-dir _site
cp web/*.html web/*.js web/*.css _site/
(cd _site && ls ./*.whl | sed 's|^\./||') > _site/wheel.txt
