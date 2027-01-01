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
    # A different video's collection must never inherit the open drawer or restore flag.
    ("aamf.smali",
     "    :goto_0\n    iput-object p2, p0, Laamf;->u:Ljava/lang/String;",
     "    :goto_0\n"
     "    invoke-virtual {p0}, Laamf;->g()V\n\n"
     "    const/4 v0, 0x0\n\n"
     "    iput-boolean v0, p0, Laamf;->t:Z\n\n"
     "    iput-object p2, p0, Laamf;->u:Ljava/lang/String;"),
    # Leaving the player can happen before the next collection arrives.
    ("aamf.smali",
     "    :cond_15\n    iput-object v6, v0, Laamf;->u:Ljava/lang/String;",
     "    :cond_15\n"
     "    invoke-virtual/range {p0 .. p0}, Laamf;->g()V\n\n"
     "    iput-object v6, v0, Laamf;->u:Ljava/lang/String;"),
    # A posted opening animation must not show a drawer after it was closed.
    ("aaln.smali",
     "    iget-object v0, p0, Laaln;->a:Laalo;\n\n",
     "    iget-object v0, p0, Laaln;->a:Laalo;\n\n"
     "    iget-boolean v1, v0, Laalo;->e:Z\n\n"
     "    if-nez v1, :proxy_open\n\n"
     "    return-void\n\n"
     "    :proxy_open\n"),
]

METHODS = [
    ("aalo.smali", "public final a(Z)V", """
    .locals 2

    const/4 v0, 0x0
    iput-boolean v0, p0, Laalo;->e:Z
    iget-object v0, p0, Laalo;->c:Landroid/view/View;
    if-eqz v0, :proxy_closed
    iget-object v1, p0, Laalo;->k:Landroid/view/animation/Animation;
    const/4 p1, 0x0
    invoke-virtual {v1, p1}, Landroid/view/animation/Animation;->setAnimationListener(Landroid/view/animation/Animation$AnimationListener;)V
    invoke-virtual {v1}, Landroid/view/animation/Animation;->cancel()V
    invoke-virtual {v0}, Landroid/view/View;->clearAnimation()V
    const/16 v1, 0x8
    invoke-virtual {v0, v1}, Landroid/view/View;->setVisibility(I)V
    iget-object v0, p0, Laalo;->h:Laamp;
    invoke-interface {v0}, Laamp;->b()V
    :proxy_closed
    return-void
"""),
    ("aalu.smali", "public final onClick(Landroid/view/View;)V", """
    .locals 1

    iget-object p1, p0, Laalu;->a:Laalo;
    const/4 v0, 0x0
    invoke-virtual {p1, v0}, Laalo;->a(Z)V
    iget-object p1, p1, Laalo;->d:Laamf;
    if-eqz p1, :proxy_closed
    invoke-virtual {p1}, Laamf;->g()V
    invoke-virtual {p1}, Laamf;->f()V
    :proxy_closed
    return-void
"""),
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
    for name, signature, body in METHODS:
        files = list(decoded.glob("smali*/" + name))
        if len(files) != 1:
            raise SystemExit("%s not found; is this YouTube 14.38.53?" % name)
        text = files[0].read_text(encoding="utf-8")
        pattern = r"\.method " + re.escape(signature) + r"\n.*?\.end method"
        replacement = ".method " + signature + "\n" + body + ".end method"
        updated, count = re.subn(pattern, lambda match: replacement, text, flags=re.S)
        if count != 1:
            raise SystemExit("%s method differs from YouTube 14.38.53" % name)
        if updated != text:
            files[0].write_text(updated, encoding="utf-8")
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
