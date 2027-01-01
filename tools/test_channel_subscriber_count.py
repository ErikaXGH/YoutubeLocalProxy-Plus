#!/usr/bin/env python3
"""Check channel subscriber count selection and native header serialization."""

from pathlib import Path
import subprocess
import tempfile

root = Path(__file__).resolve().parents[1]
proxy = root / "app/src/main/java/com/viitube/proxy"
source = (proxy / "YoutubeiResponses.java").read_text()
endpoint = (proxy / "ChannelEndpoint.java").read_text()


def extract(signature):
    start = source.index(signature)
    return source[start:source.index("\n    }", start) + len("\n    }")]


assert ".addSubscribeCount(browseRuns(channelSubscriberText(info.subscribers)))" in source
assert 'SubscriberCount.preferExact(info.subscribers,' in endpoint

java = """
package com.viitube.proxy;
import com.viitube.proxy.proto.*;
import java.util.Locale;
class ChannelSubscriberCountCheck {
    static String tr(String text) { return text; }
""" + "\n".join((
    extract("    static String fullCount("),
    extract("    static String channelSubscriberText("),
    extract("    private static VideoListProto.TextRuns browseRuns("),
)) + """
    static void check(boolean value, String message) {
        if (!value) throw new AssertionError(message);
    }

    static void header(String input, String expected) throws Exception {
        VideoListProto.Root.HeaderRender.C4Header original =
                new VideoListProto.Root.HeaderRender.C4Header()
                    .addSubscribeCount(browseRuns(channelSubscriberText(input)));
        VideoListProto.Root.HeaderRender.C4Header parsed =
                VideoListProto.Root.HeaderRender.C4Header.parseFrom(original.toByteArray());
        check(parsed.getSubscribeCount(0).getRun(0).getText().equals(expected), expected);
    }

    public static void main(String[] args) throws Exception {
        header("1382", "1,382 subscribers");
        header("1,382 subscribers", "1,382 subscribers");
        header("1 382 subscribers", "1,382 subscribers");
        header("1 subscriber", "1 subscriber");
        header("0 subscribers", "0 subscribers");
        header("1.38K subscribers", "1,380 subscribers");
        header("1K subscribers", "1,000 subscribers");
        header("1.23M subscribers", "1,230,000 subscribers");
        header("2B subscribers", "2,000,000,000 subscribers");
        header("1,38 tys. subskrybentów", "1,380 subscribers");
        header("1.2 mln subskrybentów", "1,200,000 subscribers");
        header("1 382 subskrybentów", "1,382 subscribers");
        header("", "");
        header("Subscribers hidden", "Subscribers hidden");
        check(SubscriberCount.exact("9,223,372,036,854,775,808") == -1, "overflow");
        check(SubscriberCount.displayed("999999999999999B subscribers") == -1, "abbreviated overflow");
        check(SubscriberCount.preferExact("1.38K subscribers", "1,382 subscribers")
                .equals("1,382 subscribers"), "prefer exact About count");
        check(SubscriberCount.preferExact("1,382 subscribers", "1.38K subscribers")
                .equals("1,382 subscribers"), "preserve exact header");
        check(SubscriberCount.preferExact("1.38K subscribers", "1.3K subscribers")
                .equals("1.38K subscribers"), "do not replace one estimate with another");
        check(SubscriberCount.preferExact("", "1K subscribers")
                .equals("1K subscribers"), "fallback to About");
    }
}
"""

with tempfile.TemporaryDirectory() as directory:
    directory = Path(directory)
    test = directory / "ChannelSubscriberCountCheck.java"
    test.write_text(java)
    subprocess.run(["javac", "-d", str(directory), str(proxy / "SubscriberCount.java"),
                    *(str(p) for p in (proxy / "proto").glob("*.java")), str(test)], check=True)
    subprocess.run(["java", "-cp", str(directory),
                    "com.viitube.proxy.ChannelSubscriberCountCheck"], check=True)
print("Channel subscriber count checks passed")
