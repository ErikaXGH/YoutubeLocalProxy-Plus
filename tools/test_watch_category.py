#!/usr/bin/env python3
"""Check native expanded-description category rows without Gradle."""

from pathlib import Path
import subprocess
import tempfile

root = Path(__file__).resolve().parents[1]
proto_dir = root / "app/src/main/java/com/viitube/proxy/proto"
source = (root / "app/src/main/java/com/viitube/proxy/YoutubeiResponses.java").read_text()


def extract(signature):
    start = source.index(signature)
    return source[start:source.index("\n    }", start) + len("\n    }")]


java = """
import com.viitube.proxy.proto.*;
import java.util.*;
class WatchCategoryCheck {
    static final ThreadLocal<Integer> CLIENT_VERSION = new ThreadLocal<Integer>();
    static final ThreadLocal<String> CLIENT_VERSION_FULL = new ThreadLocal<String>();
    static String tr(String s) { return s; }
""" + "\n".join(extract(s) for s in (
    "    static void setClientVersion(int major, String version) {",
    "    static boolean isClient143853() {",
    "    private static byte[] rawField(",
    "    private static byte[] formattedBytes(",
    "    private static byte[] metadataRow(",
    "    private static byte[] watchMetadataRows(",
    "    private static byte[] categoryMetadataRows(",
)) + """
    static void check(boolean value, String message) {
        if (!value) throw new AssertionError(message);
    }
    static ProtoReader field(ProtoReader r, int number) throws Exception {
        while (r.hasMore()) {
            int tag = r.readTag();
            if ((tag >>> 3) == number) return r.readMessage();
            r.skip(tag);
        }
        throw new AssertionError("missing field " + number);
    }
    public static void main(String[] args) throws Exception {
        setClientVersion(14, "14.38.53");
        check(categoryMetadataRows(null) == null, "null category");
        check(categoryMetadataRows("  ") == null, "empty category");
        java.util.List<String[]> music = Arrays.asList(
            new String[]{"Album", "Live album"},
            new String[]{"Licensed to YouTube by", "WMG"},
            new String[]{"Artist", "Gary Clark Jr., Booker T. Jones, John Mayer"},
            new String[]{"Song", "Born Under A Bad Sign (Live)"});
        byte[] rows = watchMetadataRows("Music", music);
        check(music.get(0)[0].equals("Album"), "rendering does not reorder the source credits");
        AndroidFullNextProto.SlimVideoMetadataRenderer slim =
            new AndroidFullNextProto.SlimVideoMetadataRenderer().setMetadataRows(rows);
        byte[] encoded = slim.toByteArray();
        check(Arrays.equals(encoded,
            AndroidFullNextProto.SlimVideoMetadataRenderer.parseFrom(encoded).toByteArray()),
            "row survives parsing");
        ProtoReader top = new ProtoReader(encoded, 0, encoded.length);
        ProtoReader container = field(field(top, 10), 71271859);
        ProtoReader row = field(field(container, 1), 71300886);
        ProtoReader label = field(field(row, 1), 1);
        check(label.readTag() == 10 && label.readString().equals("Category"), "label");
        check(!label.hasMore(), "native layout supplies label weight");
        ProtoReader value = field(field(row, 2), 1);
        check(value.readTag() == 10 && value.readString().equals("Music"), "category");
        check(value.readTag() == 64 && value.readInt32() == 0xff065fd4, "blue text");
        check(!value.hasMore(), "value is not bold");
        check(row.readTag() == 40 && row.readBool(), "native short divider after category");
        ProtoReader header = field(field(container, 1), 172034876);
        ProtoReader headerLabel = field(field(header, 1), 1);
        check(headerLabel.readTag() == 10 && headerLabel.readString().equals("Music in this video"),
              "music section header");
        check(!header.hasMore(), "header has no value");
        ProtoReader more = field(field(container, 1), 172034876);
        ProtoReader moreLabel = field(field(more, 1), 1);
        check(moreLabel.readTag() == 10 && moreLabel.readString().equals("Learn more"), "native link");
        ProtoReader url = field(field(moreLabel, 5), 49679253);
        check(url.readTag() == 10 && url.readString().equals(
            "https://support.google.com/youtube/answer/7680188"), "music help endpoint");
        check(moreLabel.readTag() == 64 && moreLabel.readInt32() == 0xff065fd4, "blue help link");
        ProtoReader songRow = field(field(container, 1), 71300886);
        ProtoReader songLabel = field(field(songRow, 1), 1);
        check(songLabel.readTag() == 10 && songLabel.readString().equals("Song"), "song label");
        ProtoReader songValue = field(field(songRow, 2), 1);
        check(songValue.readTag() == 10
              && songValue.readString().equals("Born Under A Bad Sign (Live)"), "song title");
        check(!songValue.hasMore(), "music value is not blue");
        ProtoReader artist = field(field(container, 1), 71300886);
        ProtoReader artistLabel = field(field(artist, 1), 1);
        check(artistLabel.readTag() == 10 && artistLabel.readString().equals("Artist"), "artist label");
        ProtoReader artistValue = field(field(artist, 2), 1);
        check(artistValue.readTag() == 10 && artistValue.readString().equals(
            "Gary Clark Jr., Booker T. Jones, John Mayer"), "complete artist credit");
        ProtoReader album = field(field(container, 1), 71300886);
        ProtoReader albumLabel = field(field(album, 1), 1);
        check(albumLabel.readTag() == 10 && albumLabel.readString().equals("Album"), "album label");
        ProtoReader albumValue = field(field(album, 2), 1);
        check(albumValue.readTag() == 10 && albumValue.readString().equals("Live album"), "album title");
        ProtoReader license = field(field(container, 1), 71300886);
        ProtoReader licenseLabel = field(field(license, 1), 1);
        check(licenseLabel.readTag() == 10
            && licenseLabel.readString().equals("Licensed to YouTube by"), "license label");
        ProtoReader licenseValue = field(field(license, 2), 1);
        check(licenseValue.readTag() == 10 && licenseValue.readString().equals("WMG"), "license value");
        check(!container.hasMore(), "all native music rows");
        check(watchMetadataRows("Music", null) != null, "category without music");
        check(watchMetadataRows("", music) != null, "music without category");
        check(watchMetadataRows("", Arrays.asList(null, new String[]{"Song", ""})) == null,
              "invalid music does not create an empty section");
        byte[] categoryOnly = categoryMetadataRows("Music");
        ProtoReader only = new ProtoReader(categoryOnly, 0, categoryOnly.length);
        ProtoReader onlyContainer = field(only, 71271859);
        ProtoReader onlyRow = field(field(onlyContainer, 1), 71300886);
        field(onlyRow, 1);
        field(onlyRow, 2);
        check(!onlyRow.hasMore() && !onlyContainer.hasMore(), "no music or divider without credits");
        setClientVersion(14, "14.38.52");
        check(categoryMetadataRows("Music") == null, "other versions unchanged");
        check(watchMetadataRows("Music", music) == null, "music rows are version-gated");
    }
}
"""

with tempfile.TemporaryDirectory() as directory:
    directory = Path(directory)
    test = directory / "WatchCategoryCheck.java"
    test.write_text(java)
    subprocess.run(
        ["javac", "-d", str(directory), *(str(p) for p in proto_dir.glob("*.java")), str(test)],
        check=True,
    )
    subprocess.run(["java", "-cp", str(directory), "WatchCategoryCheck"], check=True)
print("Watch category checks passed")
