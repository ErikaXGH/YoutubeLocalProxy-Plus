#!/usr/bin/env python3
"""Checks the locally tracked resume-playback bar."""
import subprocess
import tempfile
from pathlib import Path

source = Path(__file__).resolve().parents[1] / "app/src/main/java/com/viitube/proxy"
java = """
package com.viitube.proxy;

public class WatchProgressCheck {
    static void check(boolean value, String message) {
        if (!value) throw new AssertionError(message);
    }
    public static void main(String[] args) {
        java.io.File store = new java.io.File(args[0], "watched.txt");
        WatchProgress.init(store);
        check(WatchProgress.overlay("aaaaaaaaaaa", 0) == null, "unwatched video has no bar");
        WatchProgress.ping("aaaaaaaaaaa", "30.5,60", "", "120");
        check(WatchProgress.percent("aaaaaaaaaaa", 0) == 50, "latest position wins");
        check(WatchProgress.overlay("aaaaaaaaaaa", 0).length > 0, "watched video has a bar");
        check(WatchProgress.overlay("aaaaaaaaaaa", 0, true) == null,
                "missing account progress does not use local history");
        WatchProgress.ping("bbbbbbbbbbb", "", "bad", "120");
        check(WatchProgress.overlay("bbbbbbbbbbb", 0) == null, "malformed ping is ignored");
        check(store.length() > 0, "progress is saved");
        WatchProgress.forget();
        check(WatchProgress.overlay("aaaaaaaaaaa", 0) == null, "history clear removes progress");
    }
}
"""
with tempfile.TemporaryDirectory() as directory:
    test = Path(directory) / "WatchProgressCheck.java"
    test.write_text(java)
    subprocess.run(["javac", "-d", directory, str(source / "WatchProgress.java"), str(test),
                    *(str(p) for p in (source / "proto").glob("*.java"))], check=True)
    subprocess.run(["java", "-cp", directory, "com.viitube.proxy.WatchProgressCheck", directory], check=True)
print("Watch progress checks passed")
