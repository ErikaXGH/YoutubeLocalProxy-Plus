#!/usr/bin/env python3
"""Check music credits fetched from modern and legacy watch responses."""

from pathlib import Path
import subprocess
import tempfile

root = Path(__file__).resolve().parents[1]
source = (root / "app/src/main/java/com/viitube/proxy/InnertubeEndpoint.java").read_text()


def extract(signature):
    start = source.index(signature)
    return source[start:source.index("\n    }", start) + len("\n    }")]


assert "page.video.musicMetadataRows.addAll(musicMetadataRows(response));" in source
java = """
import java.util.*;
import java.io.IOException;
import org.json.*;
class WatchMusicCheck {
    static class Config {
        String getString(String key, String fallback) { return fallback; }
    }
    static class MusicSearch {
        static class Track {
            String videoId, title, artist, album;
            Track(String id) {
                videoId = id; title = "Never Gonna Give You Up";
                artist = "Rick Astley"; album = "Whenever You Need Somebody";
            }
        }
        static List<Track> tracks = new ArrayList<Track>();
        static List<Track> radio(String id, Config config) { return tracks; }
    }
    static JSONObject nativeCredits = new JSONObject();
    static String hl(Config config) { return "en"; }
    static JSONObject watchNextPayload(String id, Config config) throws JSONException {
        return new JSONObject().put("context", new JSONObject());
    }
    static JSONObject post(String endpoint, JSONObject payload, Config config,
            String agent, int connect, int read) throws java.io.IOException, JSONException {
        return nativeCredits;
    }
""" + "\n".join(extract(s) for s in (
    "    private static List<String[]> musicMetadataRows(",
    "    private static boolean hasMusicCredit(",
    "    private static boolean needsMusicCredits(",
    "    private static void mergeMissingMusicCredits(",
    "    private static List<String[]> supplementalMusicCredits(",
    "    private static void addMusicAttributeRows(",
    "    private static JSONArray musicCardMetadataRows(",
    "    private static String musicCardText(",
    "    private static void addMusicMetadataRow(",
    "        private static void collectObjects(",
    "    private static String runs(",
)) + """
    static void check(boolean value, String message) {
        if (!value) throw new AssertionError(message);
    }
    static JSONObject txt(String s) { return new JSONObject().put("simpleText", s); }
    static JSONObject info(String title, String value, String expanded) {
        return new JSONObject().put("infoRowRenderer", new JSONObject()
            .put("title", txt(title)).put("defaultMetadata", txt(value))
            .put("expandedMetadata", txt(expanded)));
    }
    static JSONObject section(JSONArray rows) {
        return new JSONObject().put("videoDescriptionMusicSectionRenderer", new JSONObject()
            .put("carouselLockups", new JSONArray().put(new JSONObject()
                .put("carouselLockupRenderer", new JSONObject().put("infoRows", rows)))));
    }
    static JSONObject stateRow(String key, String value) {
        return new JSONObject().put("infoRowRenderer", new JSONObject()
            .put("defaultMetadata", txt(value)).put("infoRowExpandStatusKey", key));
    }
    static JSONObject legacy(String title, String... values) {
        JSONArray contents = new JSONArray();
        for (String value : values) contents.put(txt(value));
        return new JSONObject().put("metadataRowRenderer", new JSONObject()
            .put("title", txt(title)).put("contents", contents));
    }
    static JSONObject albumCard(String badge, String title, String artist) {
        JSONArray metadata = new JSONArray();
        for (String value : new String[]{title, artist}) {
            metadata.put(new JSONObject().put("metadataParts", new JSONArray().put(
                new JSONObject().put("text", new JSONObject().put("content", value)))));
        }
        return new JSONObject().put("itemSectionRenderer", new JSONObject().put("contents",
            new JSONArray().put(new JSONObject().put("cardViewModel", new JSONObject()
                .put("bodyContent", new JSONObject().put("heroCardBodyViewModel", new JSONObject()
                    .put("topContent", new JSONObject().put("thumbnailBadgeViewModel",
                        new JSONObject().put("text", badge)))
                    .put("bodyContent", new JSONObject().put("lockupMetadataViewModel",
                        new JSONObject().put("metadata", new JSONObject()
                            .put("contentMetadataViewModel", new JSONObject()
                                .put("metadataRows", metadata)))))))))));
    }
    public static void main(String[] args) {
        check(musicMetadataRows(new JSONObject()).isEmpty(), "no music");
        JSONObject card = new JSONObject().put("videoAttributeViewModel", new JSONObject()
            .put("title", "Card song").put("subtitle", "Card artist")
            .put("secondarySubtitle", new JSONObject().put("content", "Card album")));
        JSONObject shelf = new JSONObject()
            .put("header", new JSONObject().put("richListHeaderRenderer",
                new JSONObject().put("title", txt("Music"))))
            .put("cards", new JSONArray().put(card));
        List<String[]> cardRows = musicMetadataRows(
            new JSONObject().put("horizontalCardListRenderer", shelf));
        check(cardRows.size() == 3 && cardRows.get(0)[1].equals("Card song")
            && cardRows.get(1)[1].equals("Card artist")
            && cardRows.get(2)[1].equals("Card album"), "music cards");
        JSONObject attributes = new JSONObject().put("videoAttributesSectionViewModel",
            new JSONObject().put("headerTitle", "Music")
                .put("videoAttributeViewModels", new JSONArray().put(card)));
        cardRows = musicMetadataRows(attributes);
        check(cardRows.size() == 3 && cardRows.get(0)[1].equals("Card song")
            && cardRows.get(2)[1].equals("Card album"), "new music attributes section");
        attributes.optJSONObject("videoAttributesSectionViewModel").put("headerTitle", "People mentioned");
        check(musicMetadataRows(attributes).isEmpty(), "non-music attributes ignored");
        JSONObject hero = albumCard("Album", "Whenever You Need Somebody", "Rick Astley");
        cardRows = musicMetadataRows(hero);
        check(cardRows.size() == 2 && cardRows.get(0)[0].equals("Album")
            && cardRows.get(0)[1].equals("Whenever You Need Somebody")
            && cardRows.get(1)[0].equals("Artist") && cardRows.get(1)[1].equals("Rick Astley"),
            "album-cover hero card without a Music heading; no invented song");
        check(musicMetadataRows(albumCard("Movie", "A film", "Director")).isEmpty(),
            "non-album hero cards ignored");
        check(musicMetadataRows(albumCard("Album", "", "")).isEmpty(),
            "empty album cards ignored");
        JSONObject combinedCards = new JSONObject().put("music",
            new JSONObject().put("horizontalCardListRenderer", shelf))
            .put("album", albumCard("Album", "Card album", "Card artist"));
        check(musicMetadataRows(combinedCards).size() == 3, "matching hero album credits deduplicated");
        shelf.put("header", new JSONObject().put("richListHeaderRenderer",
            new JSONObject().put("title", new JSONObject().put("content", " Music "))));
        JSONObject attributedCard = new JSONObject().put("videoAttributeViewModel",
            new JSONObject().put("title", new JSONObject().put("content", " Attributed song "))
                .put("subtitle", txt("Attributed artist")).put("secondarySubtitle", "Plain album"));
        shelf.put("cards", new JSONArray().put(attributedCard));
        cardRows = musicMetadataRows(new JSONObject().put("horizontalCardListRenderer", shelf));
        check(cardRows.size() == 3 && cardRows.get(0)[1].equals("Attributed song")
            && cardRows.get(1)[1].equals("Attributed artist")
            && cardRows.get(2)[1].equals("Plain album"), "attributed header and mixed card text");
        shelf.put("header", new JSONObject().put("richListHeaderRenderer",
            new JSONObject().put("title", "Music")));
        shelf.put("cards", new JSONArray().put(new JSONObject().put("videoAttributeViewModel",
            new JSONObject().put("title", 42).put("subtitle", new JSONObject()))));
        check(musicMetadataRows(new JSONObject().put("horizontalCardListRenderer", shelf))
            .isEmpty(), "invalid card text is not shown as music credits");
        shelf.put("header", new JSONObject().put("richListHeaderRenderer",
            new JSONObject().put("title", txt("Games"))));
        shelf.put("cards", new JSONArray().put(card));
        check(musicMetadataRows(new JSONObject().put("horizontalCardListRenderer", shelf))
            .isEmpty(), "other card rows are not music");
        JSONObject modern = section(new JSONArray()
            .put(info("Song", "Short title", "Full song title"))
            .put(info("Artist", "  Artist  ", ""))
            .put(info("Album", "", ""))
            .put(info("Licensed to YouTube by", "WMG; Publisher", "")));
        List<String[]> rows = musicMetadataRows(modern);
        check(rows.size() == 3, "empty values skipped");
        check(rows.get(0)[1].equals("Full song title"), "expanded metadata preferred");
        check(rows.get(1)[1].equals("Artist"), "values trimmed");
        JSONObject unlabeled = section(new JSONArray()
            .put(stateRow("structured-description-music-section-artists-row-state-id-0", "Artist"))
            .put(stateRow("structured-description-music-section-licenses-row-state-id-0", "Publisher")));
        JSONObject lockup = unlabeled.optJSONObject("videoDescriptionMusicSectionRenderer")
            .optJSONArray("carouselLockups").optJSONObject(0).optJSONObject("carouselLockupRenderer");
        lockup.put("videoLockup", new JSONObject().put("compactVideoRenderer",
            new JSONObject().put("title", txt("Song from video lockup"))));
        rows = musicMetadataRows(unlabeled);
        check(rows.size() == 3 && rows.get(0)[0].equals("Song")
            && rows.get(0)[1].equals("Song from video lockup")
            && rows.get(1)[0].equals("Artist")
            && rows.get(2)[0].equals("Licensed to YouTube by"),
            "modern title-less credits are not discarded");
        JSONObject unlabeledSong = section(new JSONArray()
            .put(info("", "Song in metadata", ""))
            .put(stateRow("structured-description-music-section-artists-row-state-id-0", "Artist"))
            .put(info("", "Album", "")));
        rows = musicMetadataRows(unlabeledSong);
        check(rows.size() == 3 && rows.get(0)[0].equals("Song") && rows.get(2)[0].equals("Album"),
            "song and album metadata without text labels");
        JSONObject second = section(new JSONArray().put(info("Song", "Second song", ""))
            .put(info("Artist", "Artist", "")));
        JSONObject combined = new JSONObject().put("panels", new JSONArray().put(modern).put(second));
        check(musicMetadataRows(combined).size() == 5,
            "all songs collected with their artists even when the artist is shared");
        JSONObject localized = section(new JSONArray()
            .put(info("Utwór", "Polish song", ""))
            .put(info("Wykonawca", "Polish artist", ""))
            .put(info("Licencja udzielona YouTube przez", "Label", "")));
        rows = musicMetadataRows(localized);
        check(rows.get(0)[0].equals("Song") && rows.get(1)[0].equals("Artist")
            && rows.get(2)[0].equals("Licensed to YouTube by"), "localized labels normalized");
        check(musicMetadataRows(section(new JSONArray().put(info("歌曲", "Song", ""))))
            .size() == 1, "other languages retained in explicit music sections");
        JSONArray legacyRows = new JSONArray()
            .put(legacy("Category", "Music"))
            .put(legacy("Song", "Legacy song"))
            .put(legacy("Artist", "Artist"))
            .put(legacy("LICENSED TO YOUTUBE BY", "Label", "Publisher"))
            .put(legacy("Artist", " Artist "));
        JSONObject old = new JSONObject().put("metadataRowContainerRenderer",
            new JSONObject().put("rows", legacyRows));
        rows = musicMetadataRows(old);
        check(rows.size() == 3 && rows.get(2)[1].equals("Label; Publisher"),
            "legacy music, complete licensing and deduplication");
        JSONObject albumWithLegacy = new JSONObject().put("album", hero).put("credits", old);
        rows = musicMetadataRows(albumWithLegacy);
        check(rows.size() == 4 && rows.get(2)[0].equals("Song")
            && rows.get(3)[0].equals("Licensed to YouTube by"),
            "album cards do not hide legacy song or licensing credits");
        JSONObject musicWithLicense = new JSONObject()
            .put("music", new JSONObject().put("horizontalCardListRenderer", new JSONObject()
                .put("header", new JSONObject().put("richListHeaderRenderer",
                    new JSONObject().put("title", "Music")))
                .put("cards", new JSONArray().put(card))))
            .put("credits", old);
        rows = musicMetadataRows(musicWithLicense);
        check(rows.size() == 4 && rows.get(3)[0].equals("Licensed to YouTube by"),
            "legacy licensing fills a modern music card without replacing its song");
        check(!needsMusicCredits(rows) && !needsMusicCredits(new ArrayList<String[]>()),
            "complete credits and non-music videos need no extra request");
        rows = musicMetadataRows(hero);
        check(needsMusicCredits(rows), "album-only credits require song and licensing lookup");
        nativeCredits = section(new JSONArray()
            .put(info("Licensed to YouTube by", "Sony Music; Publishers", "")));
        MusicSearch.tracks = Arrays.asList(new MusicSearch.Track("unrelated"),
            new MusicSearch.Track("dQw4w9WgXcQ"));
        mergeMissingMusicCredits(rows, supplementalMusicCredits("dQw4w9WgXcQ", new Config(), true));
        check(rows.size() == 4 && rows.get(0)[0].equals("Album")
            && rows.get(0)[1].equals("Whenever You Need Somebody")
            && hasMusicCredit(rows, "Song") && hasMusicCredit(rows, "Licensed to YouTube by"),
            "exact-video song and native licensing supplement, not rename, the album");
        check(rows.get(2)[1].equals("Sony Music; Publishers")
            && rows.get(3)[1].equals("Never Gonna Give You Up"),
            "complete licensing credit and actual song title retained");
        MusicSearch.tracks = Arrays.asList(new MusicSearch.Track("unrelated"));
        nativeCredits = new JSONObject();
        check(supplementalMusicCredits("dQw4w9WgXcQ", new Config(), true).isEmpty(),
            "related tracks are never used as the watched video's music credits");
        check(musicMetadataRows(new JSONObject().put("metadataRowContainerRenderer",
            new JSONObject().put("rows", new JSONArray().put(legacy("Category", "Music")))))
            .isEmpty(), "music category alone is not a credit");
        check(musicMetadataRows(new JSONObject().put("metadataRowContainerRenderer",
            new JSONObject().put("rows", new JSONArray().put(legacy("Artist", "Someone")))))
            .isEmpty(), "unrelated legacy artist row is not music");
        combined.put("legacy", old);
        check(musicMetadataRows(combined).size() == 5, "modern and legacy are not duplicated");
    }
}
"""

object_stub = """
package org.json;
import java.util.*;
public class JSONObject {
    final Map<String, Object> values = new LinkedHashMap<String, Object>();
    public JSONObject put(String k, Object v) { values.put(k, v); return this; }
    public Object opt(String k) { return values.get(k); }
    public Iterator<String> keys() { return values.keySet().iterator(); }
    public JSONObject optJSONObject(String k) {
        Object v = opt(k); return v instanceof JSONObject ? (JSONObject) v : null;
    }
    public JSONObject getJSONObject(String k) throws JSONException {
        JSONObject v = optJSONObject(k);
        if (v == null) throw new JSONException();
        return v;
    }
    public JSONArray optJSONArray(String k) {
        Object v = opt(k); return v instanceof JSONArray ? (JSONArray) v : null;
    }
    public String optString(String k, String fallback) {
        Object v = opt(k); return v instanceof String ? (String) v : fallback;
    }
}
"""
array_stub = """
package org.json;
import java.util.*;
public class JSONArray {
    final List<Object> values = new ArrayList<Object>();
    public JSONArray put(Object v) { values.add(v); return this; }
    public int length() { return values.size(); }
    public Object opt(int i) { return values.get(i); }
    public JSONObject optJSONObject(int i) {
        Object v = opt(i); return v instanceof JSONObject ? (JSONObject) v : null;
    }
}
"""

with tempfile.TemporaryDirectory() as directory:
    directory = Path(directory)
    files = []
    for name, text in (("WatchMusicCheck.java", java), ("org/json/JSONObject.java", object_stub),
                       ("org/json/JSONArray.java", array_stub),
                       ("org/json/JSONException.java",
                        "package org.json; public class JSONException extends Exception {}"),
                       ("android/util/Log.java",
                        "package android.util; public class Log { "
                        "public static int w(String tag, String message, Throwable e) { return 0; }}")):
        path = directory / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
        files.append(str(path))
    subprocess.run(["javac", "-d", str(directory), *files], check=True)
    subprocess.run(["java", "-cp", str(directory), "WatchMusicCheck"], check=True)
print("Watch music credits checks passed")
