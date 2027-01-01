#!/usr/bin/env python3
"""Patch YouTube 14.38.53 for the things the local proxy cannot change.

Points search suggestions and history at the proxy (the app hardcodes
suggestqueries.google.com) and makes the info card panel close when a card is
tapped or X is pressed. Requires apktool, zipalign and apksigner.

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

# (smali file, code to find, replacement)
DRAWER = [
    # Tapping a card navigates away but leaves the panel open.
    ("aakg.smali",
     "    if-eqz v0, :cond_1\n\n",
     "    if-eqz v0, :cond_1\n\n"
     "    invoke-virtual {p1}, Laamf;->g()V\n\n"),
    # X does nothing once the panel has lost track of being open, so always hide it.
    ("aalu.smali",
     "    invoke-virtual {p1}, Laamf;->f()V\n\n",
     "    invoke-virtual {p1}, Laamf;->f()V\n\n"
     "    iget-object p1, p0, Laalu;->a:Laalo;\n\n"
     "    iget-object p1, p1, Laalo;->c:Landroid/view/View;\n\n"
     "    const/16 v0, 0x8\n\n"
     "    invoke-virtual {p1, v0}, Landroid/view/View;->setVisibility(I)V\n\n"),
]


def run(*command):
    subprocess.run([str(part) for part in command], check=True)


def patch_smali(decoded):
    """Apply every patch not already present and return what changed."""
    changed = []
    urls = patched_urls = 0
    for smali in decoded.glob("smali*/**/*.smali"):
        text = smali.read_text(encoding="utf-8")
        if OLD in text:
            urls += text.count(OLD)
            smali.write_text(text.replace(OLD, NEW), encoding="utf-8")
        patched_urls += text.count(NEW)
    if urls:
        changed.append("%d suggestion URL(s)" % urls)
    elif not patched_urls:
        raise SystemExit("Suggestion URL not found; is this YouTube 14.38.53?")

    for name, old, new in DRAWER:
        files = list(decoded.glob("smali*/" + name))
        if len(files) != 1:
            raise SystemExit("%s not found; is this YouTube 14.38.53?" % name)
        text = files[0].read_text(encoding="utf-8")
        if new in text:
            continue
        if text.count(old) != 1:
            raise SystemExit("%s differs from YouTube 14.38.53" % name)
        files[0].write_text(text.replace(old, new), encoding="utf-8")
        changed.append("info card panel (%s)" % name)
    if not changed:
        raise SystemExit("This APK is already patched.")
    return changed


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

        changed = patch_smali(decoded)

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
    print("Patched %s into %s" % (", ".join(changed), args.output))


if __name__ == "__main__":
    main()
