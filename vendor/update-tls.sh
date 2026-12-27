#!/bin/sh
# Rebuilds vendor/tls from a Blood release: its pkg/tls without the tests, plus tls.patch.
#   vendor/update-tls.sh 0.0.25
# The old copy stays in place unless the patch applies cleanly.
set -eu
ver=${1:?usage: vendor/update-tls.sh VERSION}
here=$(cd "$(dirname "$0")" && pwd)
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
curl -fsSL "https://github.com/anomalyco/blood/archive/refs/tags/v$ver.tar.gz" -o "$tmp/src.tgz"
mkdir "$tmp/src"
tar -xzf "$tmp/src.tgz" -C "$tmp/src" --strip-components 1
new="$tmp/src/pkg/tls"
rm -rf "$new/io" "$new/tls-audit-onboarding.md"
find "$new" -name '*_tests.blood' -delete
cp "$tmp/src/LICENSE" "$new/LICENSE"
patch -d "$new" -p2 --fuzz 0 < "$here/tls.patch"
find "$new" \( -name '*.orig' -o -name '*.rej' \) -delete
echo "$ver" > "$new/VERSION"
rm -rf "$here/tls"
mv "$new" "$here/tls"
echo "vendor/tls is now Blood $ver with tls.patch"
