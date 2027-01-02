#!/usr/bin/env python3
"""Check native kids metadata ordering and visible, disabled actions on the JVM."""
from pathlib import Path
import subprocess
import tempfile

root = Path(__file__).resolve().parents[1]
src = root / "app/src/main/java/com/viitube/proxy"
source = (src / "YoutubeiResponses.java").read_text()


def extract(signature):
    start = source.index(signature)
    return source[start:source.index("\n    }", start) + len("\n    }")]


java = """
import com.viitube.proxy.proto.*;
import java.util.*;
class KidsMetadataCheck {
    static String tr(String s) { return s; }
    static final int ICON_LIKE=1, ICON_DISLIKE=2, ICON_SHARE=3, ICON_DOWNLOAD=4, ICON_ADDTO=5;
    static final int DOWNLOAD_BUTTON_VERSION=14;
    static class InnertubeEndpoint {
        static class Video {
            String id="abcdefghijk", title="Kids title", channel="Creator", channelId="";
            String likes="", dislikes="", published="", description="Full description", category="";
            List<String[]> musicMetadataRows;
        }
        static class WatchPage {
            Video video=new Video();
            String dateText="Published today", likeStatus="", ownerAvatar="";
            boolean madeForKids;
        }
    }
    static long parseCount(String s) { return 0; }
    static String publishedOn(String published, String date) { return date; }
    static String videoViewCount(InnertubeEndpoint.Video video, boolean shortCount) { return "10 views"; }
    static byte[] watchHashtagBadge(String title, String description) { return new byte[] {8, 2}; }
    static AndroidFullNextProto.TextRuns watchDescription(String description) { return nextRuns(description); }
    static byte[] watchMetadataRows(String category, List<String[]> rows) { return new byte[] {8, 1}; }
    static String avatarOrDefault(String avatar) { return avatar; }
    static AndroidFullNextProto.Thumbnails nextThumbnails(String url, int w, int h) {
        return new AndroidFullNextProto.Thumbnails();
    }
    static AndroidFullNextProto.BrowseNavigation nextChannelNavigation(String id) {
        return new AndroidFullNextProto.BrowseNavigation();
    }
    static AndroidFullNextProto.ButtonEndpoint shareEndpoint(String id, String title) {
        return new AndroidFullNextProto.ButtonEndpoint();
    }
    static AndroidFullNextProto.SlimMetadataButton likeButton(
            String id, boolean like, long count, String label, boolean rated) {
        return slimButton(like ? ICON_LIKE : ICON_DISLIKE, label);
    }
    static AndroidFullNextProto.SlimMetadataButton saveButton(String id) {
        return slimButton(ICON_ADDTO, "Save", new AndroidFullNextProto.ButtonEndpoint().setAddToPlaylist(id));
    }
""" + "\n".join(extract(s) for s in (
    "    private static byte[] rawField(",
    "    private static byte[] formattedBytes(",
    "    private static AndroidFullNextProto.TextRuns nextRuns(",
    "    private static VideoListProto.Thumbnails browseThumbnails(",
    "    private static byte[] youtubeKidsPromo(",
    "    private static com.viitube.proxy.proto.ProtoWriter linkButton(",
    "    private static AndroidFullNextProto.SlimMetadataButton slimButton(int icon, String text)",
    "    private static AndroidFullNextProto.SlimMetadataButton slimButton(int icon, String text,",
    "    private static AndroidFullNextProto.SlimMetadataButton disabledSlimButton(",
    "    private static byte[] kidsMetadataSection(",
    "    private static AndroidFullNextProto.SlimVideoMetadataRenderer slimMetadata(",
    "    private static String descriptionWithPublishedDate(",
)) + """
    static void check(boolean v, String message) {
        if (!v) throw new AssertionError(message);
    }
    static byte[] field(byte[] data, int number) throws Exception {
        ProtoReader r = new ProtoReader(data, 0, data.length);
        while (r.hasMore()) {
            int tag = r.readTag();
            if ((tag >>> 3) == number) return r.readBytes();
            r.skip(tag);
        }
        return null;
    }
    static String text(byte[] data) throws Exception {
        return AndroidFullNextProto.TextRuns.parseFrom(data).getRun(0).getText();
    }
    public static void main(String[] args) throws Exception {
        InnertubeEndpoint.WatchPage page = new InnertubeEndpoint.WatchPage();
        page.madeForKids = true;
        AndroidFullNextProto.SlimVideoMetadataRenderer slim = slimMetadata(page,
                new AndroidFullNextProto.AuthorRendererData.SubscribeButtonData.SubContents(), 0, 14);
        byte[] section = field(kidsMetadataSection(slim), 216561405);
        ProtoReader r = new ProtoReader(section, 0, section.length);
        int[] order = {218178449, 240664969, 217811633, 119170535, 217570036};
        List<byte[]> items = new ArrayList<byte[]>();
        for (int renderer : order) {
            check(r.readTag() == 10, "one section item per native renderer");
            byte[] item = r.readBytes();
            check(new ProtoReader(item, 0, item.length).readTag() >>> 3 == renderer,
                    "information, promo, actions, channel, description order");
            items.add(field(item, renderer));
        }
        check(r.readTag() == 18 && r.readString().equals("abcdefghijk") && !r.hasMore(),
                "section scoped to current video");
        check(text(field(items.get(0), 1)).equals("Kids title"), "title preserved");
        check(text(field(items.get(0), 2)).equals("10 views"), "views preserved");
        check(Arrays.equals(field(items.get(0), 4), new byte[] {8, 2}), "top badge preserved");
        check(text(field(items.get(1), 2)).equals("Try YouTube Kids"), "native promo title");
        byte[] thumb = field(field(field(items.get(1), 1), 1), 1);
        check(new String(thumb, java.nio.charset.StandardCharsets.UTF_8)
                .endsWith("/proxy/icon/youtube-kids.png"), "supplied icon URL");
        byte[] promoButton = field(field(items.get(1), 4), 65153809);
        check(field(promoButton, 9) != null, "kids link enabled");
        ProtoReader actions = new ProtoReader(items.get(2), 0, items.get(2).length);
        for (int i = 0; i < 5; i++) {
            check(actions.readTag() == 10, "all buttons visible");
            byte[] nativeButton = field(field(field(actions.readBytes(), 124608017), 22), 65153809);
            AndroidFullNextProto.ButtonRenderer button =
                    AndroidFullNextProto.ButtonRenderer.parseFrom(nativeButton);
            check(button.getIsDisabled() == (i >= 3), "only Download and Save disabled");
            check(button.getText().getRun(0).getText()
                    .equals(new String[] {"Like", "Dislike", "Share", "Download", "Save"}[i]), "labels preserved");
            if (i >= 3) {
                ProtoReader wire = new ProtoReader(nativeButton, 0, nativeButton.length);
                check(wire.readTag() == 24 && wire.readBool(), "APK disabled field 3");
                check(!button.hasNavigationEndpoint() && !button.hasServiceEndpoint(),
                        "disabled actions carry no executable command");
            }
        }
        check(!actions.hasMore(), "no missing or extra actions");
        check(text(field(items.get(4), 1)).equals("Published today\\n\\nFull description"),
                "published date and description preserved");
        check(Arrays.equals(field(items.get(4), 3), new byte[] {8, 1}), "metadata rows preserved");
        for (int version : new int[] {12, 14, 15}) {
            page.madeForKids = version != 14;
            AndroidFullNextProto.SlimVideoMetadataRenderer ordinary = slimMetadata(page,
                    new AndroidFullNextProto.AuthorRendererData.SubscribeButtonData.SubContents(), 0, version);
            for (AndroidFullNextProto.SlimMetadataButton b : ordinary.getButtonsList()) {
                check(!b.getButton(0).getButton().getButton().getIsDisabled(),
                        "ordinary videos and other clients unchanged");
            }
            check(ordinary.getButtons(ordinary.getButtonsCount()-1).getButton(0).getButton()
                    .getButton().hasNavigationEndpoint(), "normal Save remains actionable");
        }
    }
}
"""

with tempfile.TemporaryDirectory() as directory:
    directory = Path(directory)
    test = directory / "KidsMetadataCheck.java"
    test.write_text(java)
    subprocess.run(
        ["javac", "-d", str(directory), *(str(p) for p in (src / "proto").glob("*.java")), str(test)],
        check=True,
    )
    subprocess.run(["java", "-cp", str(directory), "KidsMetadataCheck"], check=True)
print("Native kids metadata checks passed")
