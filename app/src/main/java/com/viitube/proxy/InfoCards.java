package com.viitube.proxy;

import com.viitube.proxy.proto.AndroidPlayerProto;
import com.viitube.proxy.proto.AndroidPlayerProto.Root.InfoCards.Collection;
import com.viitube.proxy.proto.AndroidPlayerProto.Root.InfoCards.Collection.CardContainer;
import com.viitube.proxy.proto.AndroidPlayerProto.Root.InfoCards.Collection.CardContainer.Card;
import com.viitube.proxy.proto.AndroidPlayerProto.Root.InfoCards.Collection.CardContainer.Card.Content.VideoCard;
import org.json.JSONArray;
import org.json.JSONObject;

/** Builds native creator cards and timed teasers from YouTube's player response. */
final class InfoCards {
    private InfoCards() { }

    static AndroidPlayerProto.Root.InfoCards fromPlayer(JSONObject player) {
        JSONObject cards = player.optJSONObject("cards");
        JSONObject renderer = cards == null ? null : cards.optJSONObject("cardCollectionRenderer");
        JSONArray entries = renderer == null ? null : renderer.optJSONArray("cards");
        if (entries == null) return null;

        Collection collection = new Collection();
        String header = text(renderer.optJSONObject("headerText"));
        if (!header.isEmpty()) collection.setHeader(formatted(header));
        long iconDisplayTime = renderer.optLong("iconDisplayTimeMs", -1);
        if (iconDisplayTime >= 0) collection.setIconDisplayTime(iconDisplayTime);
        for (int i = 0; i < entries.length(); i++) {
            JSONObject wrapper = entries.optJSONObject(i);
            JSONObject card = wrapper == null ? null : wrapper.optJSONObject("cardRenderer");
            JSONObject content = card == null ? null : card.optJSONObject("content");
            if (content == null) continue;
            JSONObject item = content.optJSONObject("videoInfoCardContentRenderer");
            int type = 1;
            if (item == null) {
                item = content.optJSONObject("playlistInfoCardContentRenderer");
                type = 2;
            }
            if (item == null) {
                item = content.optJSONObject("channelInfoCardContentRenderer");
                type = 3;
            }
            if (item == null) continue;
            String title = text(item.optJSONObject(type == 1 ? "videoTitle"
                    : type == 2 ? "playlistTitle" : "channelTitle"));
            JSONArray cues = card.optJSONArray("cueRanges");
            if (title.isEmpty()) continue;

            byte[] endpoint = CreatorOverlays.endpoint(item.optJSONObject("action"));
            if (endpoint == null) endpoint = CreatorOverlays.endpoint(item.optJSONObject("navigationEndpoint"));
            if (endpoint == null) continue;
            VideoCard.ThumbnailList images = thumbnails(item.optJSONObject(type == 1 ? "videoThumbnail"
                    : type == 2 ? "playlistThumbnail" : "channelThumbnail"));
            Card.Content nativeContent = new Card.Content();
            if (type == 1) {
                nativeContent.setVideo(new VideoCard().setTitle(formatted(title)).setEndpoint(endpoint)
                        .setThumbnail(images)
                        .setChannel(formatted(text(item.optJSONObject("channelName"))))
                        .setViews(formatted(text(item.optJSONObject("viewCountText"))))
                        .setLength(formatted(text(item.optJSONObject("lengthString")))));
            } else if (type == 2) {
                nativeContent.setPlaylist(new Card.Content.PlaylistCard().setTitle(formatted(title))
                        .setEndpoint(endpoint).setThumbnail(images)
                        .setChannel(formatted(text(item.optJSONObject("channelName"))))
                        .setVideoCount(formatted(text(item.optJSONObject("videoCountText")))));
            } else {
                nativeContent.setChannel(new Card.Content.ChannelCard().setTitle(formatted(title))
                        .setEndpoint(endpoint).setThumbnail(images)
                        .setSubscribers(formatted(text(item.optJSONObject("channelSubscriberCount")))));
            }
            JSONObject teaser = card.optJSONObject("teaser");
            JSONObject teaserRenderer = teaser == null ? null : teaser.optJSONObject("simpleCardTeaserRenderer");
            String message = teaserRenderer == null ? "" : text(teaserRenderer.optJSONObject("message"));
            if (message.isEmpty()) message = "Suggested: " + title;
            Card nativeCard = new Card()
                    .setTeaser(new Card.TeaserContainer().setTeaser(
                            new Card.TeaserContainer.TeaserRenderer().setMessage(formatted(message))))
                    .setContent(nativeContent);
            for (int j = 0; cues != null && j < cues.length(); j++) {
                JSONObject cue = cues.optJSONObject(j);
                if (cue == null) continue;
                long start = cue.optLong("startCardActiveMs", -1);
                long duration = cue.optLong("teaserDurationMs", -1);
                long iconDuration = cue.optLong("iconAfterTeaserMs", 0);
                if (start >= 0 && duration > 0 && iconDuration >= 0) {
                    nativeCard.addCue(new Card.CueRange().setStart(start)
                            .setTeaserDuration(duration).setIconAfterTeaser(iconDuration));
                }
            }
            collection.addCard(new CardContainer().setCard(nativeCard));
        }
        return collection.getCardCount() == 0 ? null
                : new AndroidPlayerProto.Root.InfoCards().setCollection(collection);
    }

    private static VideoCard.ThumbnailList thumbnails(JSONObject images) {
        JSONArray entries = images == null ? null : images.optJSONArray("thumbnails");
        VideoCard.ThumbnailList list = new VideoCard.ThumbnailList();
        for (int i = 0; entries != null && i < entries.length(); i++) {
            JSONObject image = entries.optJSONObject(i);
            String url = image == null ? "" : image.optString("url", "");
            if (url.isEmpty()) continue;
            list.addThumbnail(new VideoCard.ThumbnailList.Thumbnail()
                    .setUrl(url.startsWith("//") ? "https:" + url : url)
                    .setWidth(image.optInt("width", 0)).setHeight(image.optInt("height", 0)));
        }
        return list;
    }

    private static AndroidPlayerProto.TextRuns formatted(String text) {
        return new AndroidPlayerProto.TextRuns().setSimpleText(text);
    }

    private static String text(JSONObject value) {
        if (value == null) return "";
        String simple = value.optString("simpleText", "");
        if (!simple.isEmpty()) return simple;
        JSONArray runs = value.optJSONArray("runs");
        StringBuilder text = new StringBuilder();
        if (runs != null) {
            for (int i = 0; i < runs.length(); i++) {
                JSONObject run = runs.optJSONObject(i);
                if (run != null) text.append(run.optString("text", ""));
            }
        }
        return text.toString();
    }
}
