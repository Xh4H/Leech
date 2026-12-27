"""Prints an SPDX 2.3 list of what a leech binary is built from.

  python3 release/sbom.py > leech.spdx.json
"""
import datetime, json, os, re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BLOOD = "https://github.com/anomalyco/blood"


def read(path):
    with open(f"{ROOT}/{path}", encoding="utf-8") as f:
        return f.read()


def package(name, version, url, commit="", note=""):
    at = f"git+{url}.git@{commit}" if commit else url
    p = {"SPDXID": f"SPDXRef-{name}", "name": name, "versionInfo": version, "downloadLocation": at, "filesAnalyzed": False,
         "licenseConcluded": "MIT", "licenseDeclared": "MIT", "copyrightText": "NOASSERTION"}
    return {**p, "comment": note} if note else p


version = re.search(r'version: "(.+?)"', read("package.blood"))[1]
tls = read("vendor/tls/VERSION").strip()
parts = [package("blood-std", tls, f"{BLOOD}/tree/v{tls}", note="Blood's standard library and runtime, linked in by the compiler")]
parts.append(package("blood-tls", tls, f"{BLOOD}/tree/v{tls}/pkg/tls", note="vendor/tls, changed by vendor/tls.patch"))
for dep in read("package.lock").split("LockedDep {")[1:]:
    field = dict(re.findall(r'(\w+): "(.*?)"', dep))
    parts.append(package(f"blood-{field['name']}", field["version"], field["url"].removesuffix(".git"), field["commit"], f"{field['path']}, {field['hash']}"))
# A build of the same commit gives the same list.
at = int(os.environ.get("SOURCE_DATE_EPOCH") or datetime.datetime.now().timestamp())
print(json.dumps({
    "spdxVersion": "SPDX-2.3", "dataLicense": "CC0-1.0", "SPDXID": "SPDXRef-DOCUMENT", "name": f"leech-{version}",
    "documentNamespace": f"https://github.com/Xh4H/Leech/releases/download/v{version}/leech.spdx.json",
    "creationInfo": {"created": datetime.datetime.fromtimestamp(at, datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), "creators": ["Tool: leech-release-sbom.py"]},
    "packages": [package("leech", version, f"https://github.com/Xh4H/Leech/tree/v{version}"), *parts],
    "relationships": [{"spdxElementId": "SPDXRef-DOCUMENT", "relationshipType": "DESCRIBES", "relatedSpdxElement": "SPDXRef-leech"}]
    + [{"spdxElementId": "SPDXRef-leech", "relationshipType": "STATIC_LINK", "relatedSpdxElement": p["SPDXID"]} for p in parts],
}, indent=2))
