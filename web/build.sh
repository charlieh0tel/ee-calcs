#!/bin/sh
# Assemble the Pages site in _site: the pages, and the package's wheel for
# them to load.  Preview with: python3 -m http.server -d _site
set -eu
cd "$(dirname "$0")/.."
rm -rf _site
uv build --wheel --out-dir _site
cp web/*.html web/*.js web/*.css _site/
(cd _site && ls ./*.whl | sed 's|^\./||') > _site/wheel.txt

# A content hash on each asset's link, so a new deploy is seen at once rather
# than after the browser's cached copy expires.
version() { sha256sum "$1" | cut -c1-12; }
(
  cd _site
  wheel=$(cat wheel.txt)
  echo "$wheel?v=$(version "$wheel")" > wheel.txt
  for asset in pi_pad.js style.css; do
    sed -i "s|\"$asset\"|\"$asset?v=$(version "$asset")\"|" ./*.html
  done
)
