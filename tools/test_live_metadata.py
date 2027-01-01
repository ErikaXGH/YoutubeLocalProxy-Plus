#!/usr/bin/env python3
"""Check active-live detection and the regional number-one Hype selection."""
import ast
from pathlib import Path
import subprocess
import tempfile

root = Path(__file__).resolve().parents[1]
source = (root / "app/src/main/java/com/viitube/proxy/InnertubeEndpoint.java").read_text()


def extract(signature):
    start = source.index(signature)
    return source[start:source.index("\n    }", start) + len("\n    }")]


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
    "public Iterator<String> keys()",
)

java = """
import java.util.*;
import org.json.*;
class LiveMetadataCheck {
    static class Config {}
    static class Video {
        String id="", title="", description="", views="", duration="", channel="", channelId="";
        String category="", published="";
        boolean live;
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
    static Video parseVideo(JSONObject renderer) {
        Video video = new Video();
        video.id = renderer.optString("videoId", renderer.optString("contentId", ""));
        return video;
    }
    static String text(JSONObject value) { return runs(value); }
""" + "\n".join(extract(signature) for signature in (
    "    static boolean isLiveVideo(",
    "        private static void collectObjects(",
    "    static void applyPlayerMetadata(",
    "    private static boolean hasAbsoluteDate(",
    "    private static String runs(",
    "    static Video topHypedVideo(",
    "    private static List<Video> collectVideos(",
    "    private static void collectVideoObjects(",
)) + """
    static void check(boolean value, String message) {
        if (!value) throw new AssertionError(message);
    }
    public static void main(String[] args) throws Exception {
        check(!isLiveVideo(new JSONObject()), "unknown duration is not live");
        check(!isLiveVideo(new JSONObject().put("isUpcoming", true).put("isLive", true)),
            "upcoming is not active");
        check(isLiveVideo(new JSONObject().put("thumbnailOverlays", new JSONArray().put(
            new JSONObject().put("thumbnailOverlayTimeStatusRenderer", new JSONObject().put("style", "LIVE"))))),
            "classic live overlay");
        check(isLiveVideo(new JSONObject().put("contentImage", new JSONObject().put(
            "thumbnailBadgeViewModel", new JSONObject().put("text", "LIVE")))), "view-model live badge");
        check(!isLiveVideo(new JSONObject().put("title", "LIVE recording")), "title is not evidence");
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
