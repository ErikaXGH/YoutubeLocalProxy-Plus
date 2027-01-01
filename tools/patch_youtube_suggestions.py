#!/usr/bin/env python3
"""Point YouTube 14.38.53's search suggestions and history at the local proxy.

The app hardcodes suggestqueries.google.com, so the proxy never sees these requests
unless the APK is changed. Requires apktool, zipalign and apksigner.

    python3 tools/patch_youtube_suggestions.py in.apk out.apk \\
        --key testkey.pk8 --cert testkey.x509.pem

Sign with the same key as the installed APK to update it without uninstalling.
"""
import argparse
from pathlib import Path
import re
import subprocess
import tempfile
import zipfile

OLD = "https://suggestqueries.google.com/complete/search?"
NEW = "http://localhost:8080/complete/search?"


def run(*command):
    subprocess.run([str(part) for part in command], check=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("input", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--key", required=True, type=Path, help="PKCS#8 private key (.pk8)")
    parser.add_argument("--cert", required=True, type=Path, help="certificate (.x509.pem)")
    args = parser.parse_args()

    with tempfile.TemporaryDirectory() as temp:
        directory = Path(temp)
        decoded = directory / "decoded"
        run("apktool", "d", "-r", "-o", decoded, args.input)

        patched = 0
        for smali in decoded.glob("smali*/**/*.smali"):
            text = smali.read_text(encoding="utf-8")
            if OLD in text:
                patched += text.count(OLD)
                smali.write_text(text.replace(OLD, NEW), encoding="utf-8")
        if not patched:
            raise SystemExit("Suggestion URL not found; is this an unpatched YouTube 14.38.53 APK?")

        rebuilt = directory / "rebuilt.apk"
        run("apktool", "b", "-o", rebuilt, decoded)

        # Keep every original entry and its compression; only take the rebuilt code.
        merged = directory / "merged.apk"
        with zipfile.ZipFile(args.input) as original, zipfile.ZipFile(rebuilt) as code, \
                zipfile.ZipFile(merged, "w") as result:
            for entry in original.infolist():
                if re.match(r"META-INF/[^/]+\.(SF|RSA|DSA|EC|MF)$", entry.filename):
                    continue
                source = code if re.match(r"classes\d*\.dex$", entry.filename) else original
                result.writestr(entry, source.read(entry.filename),
                                compress_type=entry.compress_type)

        aligned = directory / "aligned.apk"
        run("zipalign", "-p", "4", merged, aligned)
        run("apksigner", "sign", "--key", args.key, "--cert", args.cert,
            "--out", args.output, aligned)
        run("apksigner", "verify", args.output)
    print("Patched %d suggestion URL(s) into %s" % (patched, args.output))


if __name__ == "__main__":
    main()
