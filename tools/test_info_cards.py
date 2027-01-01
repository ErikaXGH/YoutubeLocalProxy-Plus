#!/usr/bin/env python3
"""Check native video cards, watch navigation and timed teasers without Gradle."""
from pathlib import Path
import subprocess
import tempfile

root = Path(__file__).resolve().parents[1]
src = root / "app/src/main/java/com/viitube/proxy"
proto = src / "proto"

object_stub = """
package org.json;
import java.util.*;
public class JSONObject {
    final Map<String, Object> values = new HashMap<String, Object>();
    public JSONObject put(String name, Object value) { values.put(name, value); return this; }
    @Override public String toString() { return values.toString(); }
    public Iterator<String> keys() { return values.keySet().iterator(); }
    public Object opt(String name) { return values.get(name); }
    public JSONObject optJSONObject(String name) {
        Object v = values.get(name); return v instanceof JSONObject ? (JSONObject) v : null;
    }
    public JSONArray optJSONArray(String name) {
        Object v = values.get(name); return v instanceof JSONArray ? (JSONArray) v : null;
    }
    public String optString(String name, String fallback) {
        Object v = values.get(name); return v == null ? fallback : v.toString();
    }
    public long optLong(String name, long fallback) {
        try { return Long.parseLong(optString(name, "")); }
        catch (NumberFormatException e) { return fallback; }
    }
    public int optInt(String name, int fallback) { return (int) optLong(name, fallback); }
    public double optDouble(String name, double fallback) {
        Object v = values.get(name); return v instanceof Number ? ((Number) v).doubleValue() : fallback;
    }
}
"""
array_stub = """
package org.json;
import java.util.*;
public class JSONArray {
    final List<Object> values = new ArrayList<Object>();
    public JSONArray put(Object value) { values.add(value); return this; }
    public int length() { return values.size(); }
    public Object opt(int index) { return values.get(index); }
    public JSONObject optJSONObject(int index) {
        Object v = values.get(index); return v instanceof JSONObject ? (JSONObject) v : null;
    }
}
"""
test = """
package com.viitube.proxy;
import org.json.*;
import com.viitube.proxy.proto.*;
class InfoCardsCheck {
    static void check(boolean value, String message) {
        if (!value) throw new AssertionError(message);
    }
    static ProtoReader field(ProtoReader reader, int number) throws Exception {
        while (reader.hasMore()) {
            int tag = reader.readTag();
            if ((tag >>> 3) == number) return reader.readMessage();
            reader.skip(tag);
        }
        throw new AssertionError("missing field " + number);
    }
    static JSONObject txt(String value) { return new JSONObject().put("simpleText", value); }
    static JSONObject player(JSONArray cards) {
        return new JSONObject().put("cards", new JSONObject().put("cardCollectionRenderer",
                new JSONObject().put("cards", cards).put("headerText", txt("Cards"))));
    }
    static JSONObject entry(JSONObject content, JSONObject cue) {
        return new JSONObject().put("cardRenderer", new JSONObject()
                .put("content", content)
                .put("teaser", new JSONObject().put("simpleCardTeaserRenderer",
                        new JSONObject().put("message", txt("Suggested"))))
                .put("cueRanges", new JSONArray().put(cue)));
    }
    static JSONObject cue(String start, String duration, String icon) {
        return new JSONObject().put("startCardActiveMs", start)
                .put("teaserDurationMs", duration).put("iconAfterTeaserMs", icon);
    }
    public static void main(String[] args) throws Exception {
        check(InfoCards.fromPlayer(new JSONObject()) == null, "no cards");
        JSONObject video = new JSONObject()
                .put("action", new JSONObject().put("watchEndpoint",
                        new JSONObject().put("videoId", "abcdefghijk")))
                .put("videoTitle", new JSONObject().put("runs", new JSONArray()
                        .put(new JSONObject().put("text", "Video "))
                        .put(new JSONObject().put("text", "title"))))
                .put("channelName", txt("Channel"))
                .put("lengthString", txt("0:14"))
                .put("videoThumbnail", new JSONObject().put("thumbnails",
                        new JSONArray().put(new JSONObject().put("url", "https://example.test/image")
                                .put("width", 320).put("height", 180))));
        JSONObject content = new JSONObject().put("videoInfoCardContentRenderer", video);
        JSONArray entries = new JSONArray()
                .put(entry(new JSONObject().put("otherRenderer", new JSONObject()), cue("1", "2", "3")))
                .put(entry(content, cue("30000", "7000", "5000")));
        AndroidPlayerProto.Root.InfoCards result = InfoCards.fromPlayer(player(entries));
        check(result != null && result.getCollection().getCardCount() == 1, "only valid video card");
        AndroidPlayerProto.Root root = new AndroidPlayerProto.Root().setCards(result);
        ProtoReader wire = new ProtoReader(root.toByteArray(), 0, root.toByteArray().length);
        wire = field(field(field(field(wire, 20), 61737181), 1), 62127609);
        check(field(field(wire, 2), 71247332).hasMore(), "native video renderer");
        AndroidPlayerProto.Root parsed = AndroidPlayerProto.Root.parseFrom(root.toByteArray());
        AndroidPlayerProto.Root.InfoCards.Collection collection = parsed.getCards().getCollection();
        check(collection.getHeader().getSimpleText().equals("Cards"), "header");
        AndroidPlayerProto.Root.InfoCards.Collection.CardContainer.Card card = collection.getCard(0).getCard();
        check(card.getContent().getVideo().getTitle().getSimpleText().equals("Video title"), "title");
        ProtoReader action = field(new ProtoReader(card.getContent().getVideo().toByteArray(), 0,
                card.getContent().getVideo().toByteArray().length), 9);
        byte[] video143853 = card.getContent().getVideo().toByteArray();
        // Slots of the app's card layout: 5 duration badge, 6 title.
        check(text(video143853, 5).equals("0:14") && text(video143853, 6).equals("Video title"),
                "native video card slots");
        action = field(action, 48687757);
        check(action.readTag() == 10 && action.readString().equals("abcdefghijk"), "native watch action");
        check(card.getContent().getVideo().getThumbnail().getThumbnail(0).getWidth() == 320, "thumbnail");
        check(card.getTeaser().getTeaser().getMessage().getSimpleText().equals("Suggested"), "teaser");
        check(card.getCue(0).getStart() == 30000 && card.getCue(0).getTeaserDuration() == 7000
                && card.getCue(0).getIconAfterTeaser() == 5000, "timing");
        result = InfoCards.fromPlayer(player(new JSONArray().put(entry(content, cue("0", "0", "5")))));
        check(result != null && result.getCollection().getCard(0).getCard().getCueCount() == 0,
                "invalid timing does not remove video card or create a teaser");
        check(InfoCards.fromPlayer(player(new JSONArray().put(entry(new JSONObject()
                .put("simpleCardContentRenderer", new JSONObject()), cue("0", "1", "5"))))) == null,
                "unrelated card types");
        JSONObject repeated = entry(content, cue("30000", "7000", "5000"));
        repeated.optJSONObject("cardRenderer").optJSONArray("cueRanges").put(cue("60000", "4000", "1000"));
        repeated.optJSONObject("cardRenderer").put("teaser", new JSONObject());
        card = InfoCards.fromPlayer(player(new JSONArray().put(repeated))).getCollection().getCard(0).getCard();
        check(card.getCueCount() == 2 && card.getCue(1).getStart() == 60000, "all teaser cues retained");
        check(card.getTeaser().getTeaser().getMessage().getSimpleText().equals("Suggested: Video title"),
                "missing teaser text includes suggested video title");
        JSONObject omittedIcon = new JSONObject().put("startCardActiveMs", "12000")
                .put("teaserDurationMs", "5000");
        JSONObject nativePlayer = player(new JSONArray().put(entry(content, omittedIcon)));
        nativePlayer.optJSONObject("cards").optJSONObject("cardCollectionRenderer")
                .put("iconDisplayTimeMs", "2500");
        collection = InfoCards.fromPlayer(nativePlayer).getCollection();
        card = collection.getCard(0).getCard();
        check(collection.getIconDisplayTime() == 2500, "creator's icon display time");
        check(card.getCueCount() == 1 && card.getCue(0).getStart() == 12000
                && card.getCue(0).getTeaserDuration() == 5000
                && card.getCue(0).getIconAfterTeaser() == 0, "omitted icon duration retains teaser");
        check(InfoCards.fromPlayer(player(new JSONArray().put(entry(new JSONObject()
                .put("videoInfoCardContentRenderer", new JSONObject().put("videoTitle", txt("Broken"))),
                omittedIcon)))) == null, "unusable navigation must not enable a dead card");
        JSONObject playlist = new JSONObject().put("playlistTitle", txt("Creator playlist"))
                .put("videoCountText", txt("10 videos")).put("action", new JSONObject()
                        .put("watchEndpoint", new JSONObject().put("videoId", "abcdefghijk")
                                .put("playlistId", "PLcreator")));
        JSONObject channel = new JSONObject().put("channelTitle", txt("Creator channel"))
                .put("channelSubscriberCount", txt("1,382 subscribers")).put("action", new JSONObject()
                        .put("browseEndpoint", new JSONObject().put("browseId", "UCcreator")));
        entries = new JSONArray()
                .put(entry(new JSONObject().put("playlistInfoCardContentRenderer", playlist), omittedIcon))
                .put(entry(new JSONObject().put("channelInfoCardContentRenderer", channel), omittedIcon));
        result = InfoCards.fromPlayer(player(entries));
        collection = AndroidPlayerProto.Root.InfoCards.parseFrom(result.toByteArray()).getCollection();
        check(collection.getCardCount() == 2, "non-video creator cards enable native collection");
        card = collection.getCard(0).getCard();
        check(card.getContent().getPlaylist().getTitle().getSimpleText().equals("Creator playlist"),
                "playlist title");
        check(card.getContent().getPlaylist().getBadge().getSimpleText().equals("10")
                && card.getContent().getPlaylist().getVideoCount().getSimpleText().equals("10 videos"),
                "playlist video count on thumbnail and below title");
        wire = new ProtoReader(card.toByteArray(), 0, card.toByteArray().length);
        action = field(field(field(wire, 2), 70870226), 8);
        action = field(action, 48687757);
        check(action.readTag() == 10 && action.readString().equals("abcdefghijk")
                && action.readTag() == 18 && action.readString().equals("PLcreator"),
                "native playlist watch action");
        card = collection.getCard(1).getCard();
        check(card.getContent().getChannel().getSubscribers().getSimpleText().equals("1,382 subscribers"),
                "channel subscriber text");
        wire = new ProtoReader(card.toByteArray(), 0, card.toByteArray().length);
        action = field(field(field(wire, 2), 62053166), 16);
        action = field(action, 48687626);
        check(action.readTag() == 18 && action.readString().equals("UCcreator"), "native channel action");

        // The shape YouTube sends now: teaser and timing in the player, content in watch-next.
        JSONObject bare = new JSONObject().put("cardRenderer", new JSONObject()
                .put("teaser", new JSONObject().put("simpleCardTeaserRenderer",
                        new JSONObject().put("message", txt("Watch this"))))
                .put("cueRanges", new JSONArray().put(cue("0", "6000", "5000"))));
        JSONObject current = player(new JSONArray().put(bare).put(bare))
                .put("videoDetails", new JSONObject().put("channelId", "UCown").put("author", "Own"));
        check(InfoCards.needsContent(current), "watch-next needed");
        JSONObject lockup = new JSONObject().put("title", txt("Next video"))
                .put("navigationEndpoint", new JSONObject().put("watchEndpoint",
                        new JSONObject().put("videoId", "abcdefghijk")));
        JSONObject linked = new JSONObject().put("title", txt("Shop")).put("endpoint",
                new JSONObject().put("urlEndpoint", new JSONObject().put("url",
                        "https://www.youtube.com/redirect?event=infocard&q=https%3A%2F%2Fexample.test%2Fa")));
        JSONArray described = new JSONArray()
                .put(compact("structuredDescriptionVideoLockupRenderer", lockup))
                .put(compact("mediaLockupRenderer", linked));
        JSONObject next = new JSONObject().put("engagementPanels", new JSONArray().put(new JSONObject()
                .put("engagementPanelSectionListRenderer", new JSONObject().put("content", new JSONObject()
                        .put("structuredDescriptionContentRenderer", new JSONObject().put("items",
                                new JSONArray().put(new JSONObject().put(
                                        "videoDescriptionInfocardsSectionRenderer",
                                        new JSONObject().put("infocards", described)))))))));
        collection = InfoCards.fromPlayer(current, next).getCollection();
        check(collection.getCardCount() == 2 && collection.getCard(0).getCard().getContent().getVideo()
                .getTitle().getSimpleText().equals("Next video"), "content from watch-next");
        card = collection.getCard(1).getCard();
        wire = new ProtoReader(card.toByteArray(), 0, card.toByteArray().length);
        action = field(field(field(field(wire, 2), 62053166), 16), 49679253);
        check(action.readTag() == 10 && action.readString().equals("https://example.test/a"), "link card");
        card = InfoCards.fromPlayer(current, null).getCollection().getCard(0).getCard();
        check(card.getContent().getChannel().getTitle().getSimpleText().equals("Own")
                && card.getTeaser().getTeaser().getMessage().getSimpleText().equals("Suggested: Watch this")
                && card.getCueCount() == 1, "teaser kept without watch-next");

        JSONObject notice = new JSONObject().put("cardRenderer", new JSONObject()
                .put("teaser", new JSONObject().put("simpleCardTeaserRenderer",
                        new JSONObject().put("message", txt("View corrections"))))
                .put("cueRanges", new JSONArray().put(cue("0", "6000", "5000"))));
        JSONObject noticeOnly = player(new JSONArray().put(notice));
        check(!InfoCards.hasCards(noticeOnly) && InfoCards.needsContent(noticeOnly),
                "a correction notice alone is not a creator card");
        check(InfoCards.fromPlayer(noticeOnly, null) == null, "no card for a correction notice");
        card = InfoCards.fromPlayer(noticeOnly, next).getCollection().getCard(0).getCard();
        check(card.getCueCount() == 0 && card.getTeaser().getTeaser().getMessage().getSimpleText()
                .equals("Suggested: Next video"), "listed card without the notice's timing");
        collection = InfoCards.fromPlayer(player(new JSONArray().put(notice).put(bare)), next)
                .getCollection();
        check(collection.getCardCount() == 1 && collection.getCard(0).getCard().getContent().getVideo()
                .getTitle().getSimpleText().equals("Next video"), "notice does not take a card's content");

        // Watch-next carries the teaser timing even when the player answer has none.
        JSONObject timed = new JSONObject().put("cardRenderer", new JSONObject()
                .put("teaser", new JSONObject().put("simpleCardTeaserRenderer",
                        new JSONObject().put("message", txt("Amazing tools"))))
                .put("cueRanges", new JSONArray().put(new JSONObject()
                        .put("startCardActiveMs", "5575").put("teaserDurationMs", "6000"))));
        next.put("frameworkUpdates", new JSONArray().put(player(new JSONArray().put(timed))));
        for (JSONObject answer : new JSONObject[] {noticeOnly,
                player(new JSONArray()).put("videoDetails", new JSONObject().put("channelId", "UCown"))}) {
            card = InfoCards.fromPlayer(answer, next).getCollection().getCard(0).getCard();
            check(card.getCueCount() == 1 && card.getCue(0).getStart() == 5575
                    && card.getTeaser().getTeaser().getMessage().getSimpleText().equals("Suggested: Amazing tools"),
                    "teaser from watch-next");
        }
        check(InfoCards.fromPlayer(new JSONObject(), next).getCollection().getCard(0).getCard()
                .getCue(0).getTeaserDuration() == 6000, "player without any card collection");
    }

    static String text(byte[] message, int number) throws Exception {
        AndroidPlayerProto.TextRuns value = new AndroidPlayerProto.TextRuns();
        value.mergeFrom(field(new ProtoReader(message, 0, message.length), number));
        return value.getSimpleText();
    }

    static JSONObject compact(String kind, JSONObject lockup) {
        return new JSONObject().put("compactInfocardRenderer",
                new JSONObject().put("content", new JSONObject().put(kind, lockup)));
    }
}
"""

with tempfile.TemporaryDirectory() as temp:
    directory = Path(temp)
    (directory / "JSONObject.java").write_text(object_stub)
    (directory / "JSONArray.java").write_text(array_stub)
    (directory / "InfoCardsCheck.java").write_text(test)
    (directory / "YoutubeiResponses.java").write_text(
        "package com.viitube.proxy; import com.viitube.proxy.proto.AndroidFullNextProto; "
        "class YoutubeiResponses { static AndroidFullNextProto.AuthorRendererData.SubscribeButtonData.SubContents "
        "nextSubscribeButton(String id,String count) { throw new AssertionError(\"not used for cards\"); } }")
    subprocess.run(["javac", "-d", str(directory), *(str(p) for p in proto.glob("*.java")),
                    str(src / "InfoCards.java"), str(src / "CreatorOverlays.java"),
                    str(directory / "YoutubeiResponses.java"), str(directory / "JSONObject.java"),
                    str(directory / "JSONArray.java"), str(directory / "InfoCardsCheck.java")], check=True)
    subprocess.run(["java", "-cp", str(directory), "com.viitube.proxy.InfoCardsCheck"], check=True)
print("Info card checks passed")
