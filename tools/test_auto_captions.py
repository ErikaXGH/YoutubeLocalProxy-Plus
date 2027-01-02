#!/usr/bin/env python3
"""Check native auto-caption cue timing and alignment without Gradle."""

from pathlib import Path
import subprocess
import tempfile

root = Path(__file__).resolve().parents[1]
source = (root / "app/src/main/java/com/viitube/proxy/CaptionsEndpoint.java").read_text()
assert '"asr".equalsIgnoreCase(track.kind)' in source
assert '"captions_v5"' in source


def extract(signature):
    start = source.index(signature)
    return source[start:source.index("\n    }", start) + len("\n    }")]


patterns = source[source.index("    private static final int CAPTION_WIDTH"):]
patterns = patterns[:patterns.index("\n\n")]

java = """
import java.util.ArrayList;
import java.util.List;

class AutoCaptionsCheck {
    static class Track {
        String languageCode = "en";
        String kind = "asr";
        String name = "";
    }
""" + patterns + "\n" + "\n".join(extract(signature) for signature in (
    "    static String toTranscript(String timedtext) {",
    "    static String toTranscript(String timedtext, boolean nativeAutoCaptionStyle) {",
    "    private static String wordTimedUrl(",
    "    private static class Line {",
    "    private static void addWords(",
    "    private static String toRollingCaptions(",
    "    private static boolean nativeAutoCaptionVersion(",
    "    private static long attribute(",
    "    private static String seconds(",
    "    static String proxyUrl(String baseUrl, String videoId, Track track) {",
    "    static String proxyUrl(String baseUrl, String videoId, Track track, int clientMajorVersion) {",
    "    private static String encode(",
)) + """
    static void check(boolean value, String message) {
        if (!value) throw new AssertionError(message);
    }
    public static void main(String[] args) {
        check(nativeAutoCaptionVersion("13") && nativeAutoCaptionVersion("14"),
              "native caption style applies to versions 13 and 14");
        check(!nativeAutoCaptionVersion("12") && !nativeAutoCaptionVersion("15")
              && !nativeAutoCaptionVersion(null), "other versions retain default captions");
        Track track = new Track();
        check(proxyUrl("http://localhost", "abcdefghijk", track, 13)
                .contains("native_caption_version=13"), "version 13 caption route");
        check(proxyUrl("http://localhost", "abcdefghijk", track, 14)
                .contains("native_caption_version=14"), "version 14 caption route");
        check(!proxyUrl("http://localhost", "abcdefghijk", track, 15)
                .contains("native_caption_version"), "other versions keep default route");

        String timedtext = "<timedtext format=\\"3\\"><body>"
            + "<p t=\\"1000\\" d=\\"3000\\"><s>hello</s><s t=\\"350\\"> there</s></p>"
            + "<p t=\\"2000\\" d=\\"2000\\" a=\\"1\\">\\n</p>"
            + "<p t=\\"2010\\" d=\\"2000\\"><s>you</s><s t=\\"300\\">&#39;re</s>"
            + "<s t=\\"600\\"> &lt;here&gt;</s></p>"
            + "<p t=\\"9000\\" d=\\"1000\\"><s>later</s></p>"
            + "</body></timedtext>";
        String automatic = toTranscript(timedtext, true);
        check(automatic.contains("<timedtext format=\\"3\\">"), "native format 3");
        check(automatic.contains("ap=\\"6\\""), "window anchored bottom left");
        String[] cues = {
            "<p t=\\"1000\\" d=\\"350\\" wp=\\"1\\" ws=\\"1\\">hello</p>",
            "<p t=\\"1350\\" d=\\"660\\" wp=\\"1\\" ws=\\"1\\">hello there</p>",
            "<p t=\\"2010\\" d=\\"300\\" wp=\\"1\\" ws=\\"1\\">hello there\\nyou</p>",
            "<p t=\\"2310\\" d=\\"300\\" wp=\\"1\\" ws=\\"1\\">hello there\\nyou&#39;re</p>",
            "<p t=\\"2610\\" d=\\"1400\\" wp=\\"1\\" ws=\\"1\\">"
                + "hello there\\nyou&#39;re &amp;lt;here&amp;gt;</p>",
            "<p t=\\"9000\\" d=\\"1000\\" wp=\\"1\\" ws=\\"1\\">later</p>",
        };
        check(automatic.split("<p ").length == cues.length + 1, "one cue per word");
        for (String cue : cues) check(automatic.contains(cue), "missing " + cue);

        // Two-row sentences with no word times: one word at a time, never over two rows.
        String sentences = toTranscript("<timedtext format=\\"3\\"><body>"
            + "<p t=\\"0\\" d=\\"5000\\">Does more frames equal better animation?\\n"
            + "I&#39;m sure you&#39;ve probably thought about</p>"
            + "<p t=\\"4000\\" d=\\"5000\\">this or you&#39;re curious, but there&#39;s only\\n"
            + "one way to find out. So, in this video</p></body></timedtext>", true);
        java.util.regex.Matcher shown = CUE.matcher(sentences);
        int count = 0;
        while (shown.find()) {
            count++;
            check(shown.group(2).split("\\n").length <= 2, "two rows: " + shown.group(2));
        }
        check(count == 28, "a cue for every word, got " + count);
        check(sentences.contains(">Does</p>") && sentences.contains(">Does more</p>"),
              "words are added one by one");
        check(wordTimedUrl("http://y/t?v=a").equals("http://y/t?v=a&fmt=srv3")
              && wordTimedUrl("http://y/t?fmt=srv1&v=a").equals("http://y/t?fmt=srv3&v=a"),
              "word-timed format is asked for");

        String uploaded = toTranscript("<timedtext><body><p t=\\"1000\\" d=\\"1500\\">"
            + "a full sentence</p></body></timedtext>", false);
        check(uploaded.contains("<text start=\\"1.000\\" dur=\\"1.500\\">a full sentence</text>"),
              "uploaded captions remain phrase-based");
        check(!uploaded.contains("a=\\"1\\""), "alignment change only applies to auto captions");
    }
}
"""

with tempfile.TemporaryDirectory() as directory:
    directory = Path(directory)
    test = directory / "AutoCaptionsCheck.java"
    test.write_text(java)
    subprocess.run(["javac", "-d", str(directory), str(test)], check=True)
    subprocess.run(["java", "-cp", str(directory), "AutoCaptionsCheck"], check=True)
print("Auto-caption checks passed")
