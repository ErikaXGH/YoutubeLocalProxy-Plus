#!/usr/bin/env python3
"""Check that the related shelf retains its native Autoplay header."""

from pathlib import Path
import subprocess
import tempfile

root = Path(__file__).resolve().parents[1]
proto_dir = root / "app/src/main/java/com/viitube/proxy/proto"
source = (root / "app/src/main/java/com/viitube/proxy/YoutubeiResponses.java").read_text()


def extract(signature):
    start = source.index(signature)
    return source[start:source.index("\n    }", start) + len("\n    }")]


assert "results.addContent(listEntry().addShelf(relatedShelf(page.related)));" in source
assert "addRelatedShelf(" not in source
assert "addWatchFilterChips(" not in source
java = """
import com.viitube.proxy.proto.*;
import java.util.*;
class WatchAutoplayCheck {
    static class InnertubeEndpoint {
        static class Video {}
    }
    static String tr(String s) { return s; }
    static AndroidFullNextProto.CompactVideoRenderer nextVideo(InnertubeEndpoint.Video video) {
        return new AndroidFullNextProto.CompactVideoRenderer();
    }
""" + "\n".join(extract(s) for s in (
    "    private static AndroidFullNextProto.TextRuns nextRuns(",
    "    private static AndroidFullNextProto.ShelfRenderer relatedShelf(",
)) + """
    static void check(boolean value, String message) {
        if (!value) throw new AssertionError(message);
    }
    public static void main(String[] args) throws Exception {
        byte[] bytes = relatedShelf(Arrays.asList(new InnertubeEndpoint.Video())).toByteArray();
        AndroidFullNextProto.ShelfRenderer shelf = AndroidFullNextProto.ShelfRenderer.parseFrom(bytes);
        check(shelf.getTitle().getRun(0).getText().equals("Up next"), "Up next title");
        check(shelf.getContent().getShelfContent().getItemCount() == 1, "related video retained");
        check(shelf.getAutoplayToggle().getButtonCount() == 1, "Autoplay switch retained");
        check(shelf.getAutoplayToggle().getButton(0).getDefaultText().getRun(0).getText()
                .equals("Autoplay"), "Autoplay label");
        ProtoReader reader = new ProtoReader(bytes, 0, bytes.length);
        while (reader.hasMore()) {
            int tag = reader.readTag();
            check((tag >>> 3) != 36, "no chip header replacing Autoplay");
            check((tag >>> 3) != 23, "header not suppressed");
            reader.skip(tag);
        }
    }
}
"""

with tempfile.TemporaryDirectory() as directory:
    directory = Path(directory)
    test = directory / "WatchAutoplayCheck.java"
    test.write_text(java)
    subprocess.run(
        ["javac", "-d", str(directory), *(str(p) for p in proto_dir.glob("*.java")), str(test)],
        check=True,
    )
    subprocess.run(["java", "-cp", str(directory), "WatchAutoplayCheck"], check=True)
print("Watch Autoplay checks passed")
