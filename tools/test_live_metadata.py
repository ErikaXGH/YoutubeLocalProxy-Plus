#!/usr/bin/env python3
"""Check active-live detection and the regional number-one Hype selection."""
import ast
from pathlib import Path
import subprocess
import tempfile

root = Path(__file__).resolve().parents[1]
source = (root / "app/src/main/java/com/viitube/proxy/InnertubeEndpoint.java").read_text()
responses = (root / "app/src/main/java/com/viitube/proxy/YoutubeiResponses.java").read_text()
player_source = (root / "app/src/main/java/com/viitube/proxy/PlayerLookup.java").read_text()


def extract(signature, text=source):
    start = text.index(signature)
    opening = text.index("{", start)
    depth = 0
    for index in range(opening, len(text)):
        if text[index] == "{":
            depth += 1
        elif text[index] == "}":
            depth -= 1
            if depth == 0:
                return text[start:index + 1]
    raise ValueError(signature)


stubs = {}
for node in ast.parse((root / "tools/test_watch_music.py").read_text()).body:
    if isinstance(node, ast.Assign):
        for name in node.targets:
            if isinstance(name, ast.Name) and name.id in ("object_stub", "array_stub"):
                stubs[name.id] = ast.literal_eval(node.value)
stubs["object_stub"] = stubs["object_stub"].replace(
    "public Iterator<String> keys()",
    "public JSONObject getJSONObject(String k) { return optJSONObject(k); } "
    "public boolean has(String k) { return values.containsKey(k); } "
    "public boolean optBoolean(String k, boolean fallback) { "
    "Object v = opt(k); return v instanceof Boolean ? (Boolean) v : fallback; } "
    "public int optInt(String k, int fallback) { "
    "Object v = opt(k); return v instanceof Number ? ((Number) v).intValue() : fallback; } "
    "public double optDouble(String k, double fallback) { "
    "Object v = opt(k); return v instanceof Number ? ((Number) v).doubleValue() : fallback; } "
    "public Iterator<String> keys()",
)

java = """
import java.util.*;
import org.json.*;
class LiveMetadataCheck {
    static class Config {}
    static class Video {
        String id="", title="", description="", views="", duration="", channel="", channelId="";
        String category="", published="", concurrentViewers="", thumbnail="", channelAvatar="";
        boolean live;
        int watched;
    }
    static JSONObject server;
    static JSONObject context(Config config) {
        return new JSONObject().put("context", new JSONObject().put("client", new JSONObject()));
    }
    static JSONObject requestFast(String endpoint, JSONObject payload, Config config) {
        check(endpoint.equals("browse") && payload.optString("browseId", "").equals("FEhype_leaderboard"),
            "official Hype browse request");
        check(payload.optJSONObject("context").optJSONObject("client").optString("gl", "").equals("PL"),
            "request region preserved");
        return server;
    }
    static boolean isValidVideoId(String id) { return id.matches("[A-Za-z0-9_-]{11}"); }
    static boolean containsVideo(List<Video> videos, String id) {
        for (Video video : videos) if (video.id.equals(id)) return true;
        return false;
    }
    static boolean isTruncated(String value) { return false; }
    static String findFirst(Object value, String key) { return ""; }
    static String channelAvatar(JSONObject value) { return ""; }
    static String thumbnail(JSONObject value) { return ""; }
    static final java.util.regex.Pattern COMPACT_COUNT =
        java.util.regex.Pattern.compile("[0-9][0-9.,]*\\\\s*[kmb]?");
    static String text(JSONObject value) { return runs(value); }
    static String tr(String s) { return s; }
    static long parseCount(String s) { return Long.parseLong(numericCount(s)); }
    static String shortCount(long n, String unit) { return n + " " + unit; }
    static class InnertubeEndpoint { static class Video extends LiveMetadataCheck.Video {} }
""" + "\n".join(extract(signature) for signature in (
    "    static boolean isLiveVideo(",
    "    static int watchedPercent(",
    "    static Video parseVideo(JSONObject renderer)",
    "    static Video parseVideo(JSONObject renderer,",
    "    private static Video parseLockupVideo(",
    "        private static void collectObjects(",
    "    static void applyPlayerMetadata(",
    "    static void applyLiveViewCount(",
    "    private static String watchingCount(",
    "        static String numericCount(",
    "    private static boolean hasAbsoluteDate(",
    "    private static String runs(",
    "    static Video topHypedVideo(",
    "    private static List<Video> collectVideos(",
    "    private static void collectVideoObjects(",
)) + "\n" + extract("    static String videoViewCount(", responses) + "\n" + extract(
    "    static String fullCount(", responses) + "\n" + extract(
    "    private static JSONObject slimMetadata(", player_source) + """
    static void check(boolean value, String message) {
        if (!value) throw new AssertionError(message);
    }
    public static void main(String[] args) throws Exception {
        check(watchedPercent(new JSONObject().put("thumbnailOverlays", new JSONArray().put(
            new JSONObject().put("thumbnailOverlayResumePlaybackRenderer",
                new JSONObject().put("percentDurationWatched", 42))))) == 42,
            "account resume playback");
        check(watchedPercent(new JSONObject().put("thumbnailOverlayProgressBarViewModel",
            new JSONObject().put("startPercent", 0).put("endPercent", 62.5))) == 63,
            "modern account progress uses endPercent");
        JSONObject wrapped = new JSONObject().put("lockupViewModel", new JSONObject()
            .put("contentId", "aaaaaaaaaaa")).put("thumbnailOverlays", new JSONArray().put(
                new JSONObject().put("thumbnailOverlayResumePlaybackRenderer",
                    new JSONObject().put("percentDurationWatched", 42))));
        check(parseVideo(wrapped).watched == 42, "wrapper retains account progress");
        check(collectVideos(new JSONObject().put("videoWithContextRenderer", new JSONObject()
            .put("videoId", "aaaaaaaaaaa").put("thumbnailOverlays", new JSONArray().put(
                new JSONObject().put("thumbnailOverlayResumePlaybackRenderer",
                    new JSONObject().put("percentDurationWatched", 42))))), 1)
                .get(0).watched == 42, "account history context cards retain progress");
        check(!isLiveVideo(new JSONObject()), "unknown duration is not live");
        check(!isLiveVideo(new JSONObject().put("isUpcoming", true).put("isLive", true)),
            "upcoming is not active");
        check(isLiveVideo(new JSONObject().put("thumbnailOverlays", new JSONArray().put(
            new JSONObject().put("thumbnailOverlayTimeStatusRenderer", new JSONObject().put("style", "LIVE"))))),
            "classic live overlay");
        check(isLiveVideo(new JSONObject().put("contentImage", new JSONObject().put(
            "thumbnailBadgeViewModel", new JSONObject().put("text", "LIVE")))), "view-model live badge");
        check(!isLiveVideo(new JSONObject().put("title", "LIVE recording")), "title is not evidence");
        Video feed = parseVideo(new JSONObject().put("videoId", "aaaaaaaaaaa").put("isLive", true)
            .put("viewCountText", new JSONObject().put("simpleText", "1.2K watching")));
        check(feed.live && feed.concurrentViewers.equals("1200"), "classic feed concurrent count");
        feed = parseVideo(new JSONObject().put("videoId", "aaaaaaaaaaa").put("isLive", true)
            .put("viewCountText", new JSONObject().put("simpleText", "999,999 views")));
        check(feed.concurrentViewers.isEmpty(), "feed lifetime views are not concurrent viewers");
        JSONObject lockup = new JSONObject().put("isLive", true).put("contentId", "aaaaaaaaaaa")
            .put("metadata", new JSONObject().put("lockupMetadataViewModel", new JSONObject()
                .put("metadata", new JSONObject().put("contentMetadataViewModel", new JSONObject()
                    .put("metadataRows", new JSONArray().put(new JSONObject()
                        .put("metadataParts", new JSONArray().put(new JSONObject()
                            .put("text", new JSONObject().put("content", "2.5K watching"))))))))));
        feed = parseLockupVideo(lockup);
        check(feed.concurrentViewers.equals("2500") && feed.channel.isEmpty(),
            "view-model count is not mistaken for a channel");
        Video video = new Video();
        JSONObject player = new JSONObject().put("videoDetails", new JSONObject().put("isLiveContent", true));
        applyPlayerMetadata(video, player);
        check(!video.live, "past live recording is not live");
        player.optJSONObject("videoDetails").put("isLive", true);
        applyPlayerMetadata(video, player);
        check(video.live, "active player metadata");
        player.optJSONObject("videoDetails").put("isLive", false);
        applyPlayerMetadata(video, player);
        check(!video.live, "completed player clears stale live state");
        InnertubeEndpoint.Video live = new InnertubeEndpoint.Video();
        live.views = "999999";
        JSONObject count = new JSONObject().put("isLive", true).put("viewCount",
            new JSONObject().put("simpleText", "1,234 watching now"));
        applyLiveViewCount(live, count);
        check(live.live && live.concurrentViewers.equals("1234"), "watch page concurrent viewers");
        check(videoViewCount(live, false).equals("1,234 watching"), "full concurrent count");
        JSONObject activePlayer = new JSONObject().put("videoDetails", new JSONObject()
            .put("isLive", true).put("viewCount", "999999"));
        applyPlayerMetadata(live, slimMetadata(activePlayer));
        check(live.concurrentViewers.equals("1234") && !videoViewCount(live, true).contains("999999"),
            "player lifetime views do not replace concurrent viewers");
        activePlayer.put("microformat", new JSONObject().put("playerMicroformatRenderer",
            new JSONObject().put("liveBroadcastDetails", new JSONObject()
                .put("isLiveNow", true).put("concurrentViewers", "4321"))));
        applyPlayerMetadata(live, slimMetadata(activePlayer));
        check(live.concurrentViewers.equals("4321"), "slim metadata preserves active viewer count");
        activePlayer.optJSONObject("videoDetails").put("isLive", false);
        activePlayer.optJSONObject("microformat").optJSONObject("playerMicroformatRenderer")
            .optJSONObject("liveBroadcastDetails").put("isLiveNow", false);
        applyPlayerMetadata(live, slimMetadata(activePlayer));
        check(!live.live && live.concurrentViewers.isEmpty()
                && videoViewCount(live, false).equals("999,999 views"), "finished stream returns to views");
        live.live = true;
        check(videoViewCount(live, false).equals("Watching now"), "missing count is not lifetime views");
        applyLiveViewCount(live, new JSONObject().put("isLive", true).put("viewCount",
            new JSONObject().put("simpleText", "0 watching")));
        check(videoViewCount(live, false).equals("0 watching"), "explicit zero is preserved");
        check(watchingCount("999,999 views").isEmpty(), "lifetime views are not a watcher count");
        check(watchingCount("1 234 watching").equals("1234"), "space-grouped watcher count");
        server = new JSONObject().put("contents", new JSONArray()
            .put(new JSONObject().put("videoRenderer", new JSONObject().put("videoId", "invalid")))
            .put(new JSONObject().put("lockupViewModel", new JSONObject().put("contentId", "aaaaaaaaaaa")))
            .put(new JSONObject().put("videoRenderer", new JSONObject().put("videoId", "bbbbbbbbbbb"))));
        check(topHypedVideo("PL", new Config()).id.equals("aaaaaaaaaaa"), "first ranked Hype video");
        server = new JSONObject();
        check(topHypedVideo("PL", new Config()) == null, "no fabricated leaderboard fallback");
    }
}
"""
with tempfile.TemporaryDirectory() as directory:
    directory = Path(directory)
    files = []
    for name, text in (
        ("LiveMetadataCheck.java", java),
        ("org/json/JSONObject.java", stubs["object_stub"]),
        ("org/json/JSONArray.java", stubs["array_stub"]),
        ("org/json/JSONException.java", "package org.json; public class JSONException extends Exception {}"),
        ("android/util/Log.java", "package android.util; public class Log { "
         "public static int i(String t,String m) { return 0; } }"),
    ):
        file = directory / name
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(text)
        files.append(str(file))
    subprocess.run(["javac", "-d", str(directory), *files], check=True)
    subprocess.run(["java", "-cp", str(directory), "LiveMetadataCheck"], check=True)
print("Live metadata and Hype leaderboard checks passed")
