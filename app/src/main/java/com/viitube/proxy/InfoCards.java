package com.viitube.proxy;

import com.viitube.proxy.proto.AndroidPlayerProto;
import com.viitube.proxy.proto.AndroidPlayerProto.Root.InfoCards.Collection;
import com.viitube.proxy.proto.AndroidPlayerProto.Root.InfoCards.Collection.CardContainer;
import com.viitube.proxy.proto.AndroidPlayerProto.Root.InfoCards.Collection.CardContainer.Card;
import com.viitube.proxy.proto.AndroidPlayerProto.Root.InfoCards.Collection.CardContainer.Card.Content.VideoCard;
import com.viitube.proxy.proto.ProtoWriter;
import java.util.regex.Matcher;
import java.util.regex.Pattern;
import org.json.JSONArray;
import org.json.JSONObject;

/** Builds native creator cards and timed teasers from YouTube's player response. */
final class InfoCards {
    private InfoCards() { }

    private static JSONObject collection(JSONObject player) {
        JSONObject cards = player.optJSONObject("cards");
        return cards == null ? null : cards.optJSONObject("cardCollectionRenderer");
    }

    /** The watch-next answer may keep the card collection below its top level. */
    private static JSONObject nestedCollection(Object node) {
        if (node instanceof JSONObject) {
            JSONObject object = (JSONObject) node;
            JSONObject found = object.optJSONObject("cardCollectionRenderer");
            if (found != null) return found;
            java.util.Iterator<String> names = object.keys();
            while (names.hasNext()) {
                found = nestedCollection(object.opt(names.next()));
                if (found != null) return found;
            }
        } else if (node instanceof JSONArray) {
            JSONArray array = (JSONArray) node;
            for (int i = 0; i < array.length(); i++) {
                JSONObject found = nestedCollection(array.opt(i));
                if (found != null) return found;
            }
        }
        return null;
    }

    /** Whether the answer has a creator card; a correction notice alone does not count. */
    static boolean hasCards(JSONObject player) {
        return creatorCards(collection(player), false);
    }

    /** Whether a creator card says when its teaser appears. */
    static boolean hasTimedCards(JSONObject player) {
        return creatorCards(collection(player), true);
    }

    private static boolean creatorCards(JSONObject renderer, boolean timed) {
        JSONArray entries = renderer == null ? null : renderer.optJSONArray("cards");
        for (int i = 0; entries != null && i < entries.length(); i++) {
            JSONObject card = child(entries.optJSONObject(i), "cardRenderer");
            if (card == null || corrections(card)) continue;
            if (!timed) return true;
            JSONArray cues = card.optJSONArray("cueRanges");
            for (int j = 0; cues != null && j < cues.length(); j++) {
                JSONObject cue = cues.optJSONObject(j);
                if (cue != null && cue.optLong("startCardActiveMs", -1) >= 0
                        && cue.optLong("teaserDurationMs", -1) > 0) return true;
            }
        }
        return false;
    }

    /** Whether any card arrived as teaser and timing only, leaving its content to the watch-next answer. */
    static boolean needsContent(JSONObject player) {
        JSONObject renderer = collection(player);
        JSONArray entries = renderer == null ? null : renderer.optJSONArray("cards");
        for (int i = 0; entries != null && i < entries.length(); i++) {
            JSONObject card = child(entries.optJSONObject(i), "cardRenderer");
            if (card != null && card.optJSONObject("content") == null) return true;
        }
        return false;
    }

    static AndroidPlayerProto.Root.InfoCards fromPlayer(JSONObject player) {
        return fromPlayer(player, null);
    }

    static AndroidPlayerProto.Root.InfoCards fromPlayer(JSONObject player, JSONObject next) {
        JSONObject renderer = collection(player);
        if (!creatorCards(renderer, true)) {
            JSONObject watch = nestedCollection(next);
            if (creatorCards(watch, true)) renderer = watch;
        }
        JSONArray entries = renderer == null ? null : renderer.optJSONArray("cards");
        if (entries == null) return null;
        JSONObject section = descriptionSection(next);
        JSONArray described = section == null ? null : section.optJSONArray("infocards");
        int nextDescribed = 0;

        Collection collection = new Collection();
        String header = text(renderer.optJSONObject("headerText"));
        if (!header.isEmpty()) collection.setHeader(formatted(header));
        long iconDisplayTime = renderer.optLong("iconDisplayTimeMs", -1);
        if (iconDisplayTime >= 0) collection.setIconDisplayTime(iconDisplayTime);
        for (int i = 0; i < entries.length(); i++) {
            JSONObject wrapper = entries.optJSONObject(i);
            JSONObject card = wrapper == null ? null : wrapper.optJSONObject("cardRenderer");
            // The app has no corrections panel, and the notice is not one of the creator's cards.
            if (card == null || corrections(card)) continue;
            JSONObject teaser = card.optJSONObject("teaser");
            JSONObject teaserRenderer = teaser == null ? null : teaser.optJSONObject("simpleCardTeaserRenderer");
            String message = teaserRenderer == null ? "" : text(teaserRenderer.optJSONObject("message"));
            JSONArray cues = card.optJSONArray("cueRanges");

            Item item;
            if (card.optJSONObject("content") != null) {
                item = legacy(card.optJSONObject("content"));
            } else {
                item = null;
                int index = nextDescribed++;
                if (described != null && index < described.length()) {
                    item = described(child(described.optJSONObject(index), "compactInfocardRenderer"));
                }
                if (item == null) item = ownChannel(player, section, message);
            }
            if (item == null) continue;
            Card.Content nativeContent = item.content();
            if (message.isEmpty()) message = item.title;
            if (!message.startsWith("Suggested")) message = "Suggested: " + message;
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
        // No timing is known for cards only the description lists, so they get no timed teaser.
        if (!creatorCards(renderer, false)) {
            for (int i = 0; described != null && i < described.length(); i++) {
                Item item = described(child(described.optJSONObject(i), "compactInfocardRenderer"));
                if (item == null) continue;
                collection.addCard(new CardContainer().setCard(new Card()
                        .setTeaser(new Card.TeaserContainer().setTeaser(new Card.TeaserContainer
                                .TeaserRenderer().setMessage(formatted("Suggested: " + item.title))))
                        .setContent(item.content())));
            }
        }
        return collection.getCardCount() == 0 ? null
                : new AndroidPlayerProto.Root.InfoCards().setCollection(collection);
    }

    private static final int VIDEO = 1;
    private static final int PLAYLIST = 2;
    private static final int CHANNEL = 3;
    private static final Pattern NUMBER = Pattern.compile("[0-9]+(?:[.,][0-9]+)*");

    private static final class Item {
        int type;
        String title;
        byte[] endpoint;
        JSONObject images;
        String byline = "";
        /** Views of a video, size of a playlist, subscribers of a channel. */
        String count = "";
        String length = "";

        Card.Content content() {
            Card.Content content = new Card.Content();
            if (type == VIDEO) {
                content.setVideo(new VideoCard().setTitle(formatted(title)).setEndpoint(endpoint)
                        .setThumbnail(thumbnails(images)).setChannel(formatted(byline))
                        .setViews(formatted(count)).setLength(formatted(length)));
            } else if (type == PLAYLIST) {
                Card.Content.PlaylistCard playlist = new Card.Content.PlaylistCard()
                        .setTitle(formatted(title)).setEndpoint(endpoint)
                        .setThumbnail(thumbnails(images)).setChannel(formatted(byline));
                // The number over the thumbnail is a separate field from the line below the title.
                Matcher number = NUMBER.matcher(count);
                if (number.find()) playlist.setBadge(formatted(number.group()));
                playlist.setVideoCount(formatted(count.matches("[0-9.,]+")
                        ? count + (count.equals("1") ? " video" : " videos") : count));
                content.setPlaylist(playlist);
            } else {
                content.setChannel(new Card.Content.ChannelCard().setTitle(formatted(title))
                        .setEndpoint(endpoint).setThumbnail(thumbnails(images))
                        .setSubscribers(formatted(count)));
            }
            return content;
        }
    }

    private static Item item(int type, String title, byte[] endpoint, JSONObject images) {
        if (title.isEmpty() || endpoint == null) return null;
        Item item = new Item();
        item.type = type;
        item.title = title;
        item.endpoint = endpoint;
        item.images = images;
        return item;
    }

    /** Content carried by the player answer itself. */
    private static Item legacy(JSONObject content) {
        int type = VIDEO;
        String prefix = "video";
        JSONObject renderer = content.optJSONObject("videoInfoCardContentRenderer");
        if (renderer == null) {
            renderer = content.optJSONObject("playlistInfoCardContentRenderer");
            type = PLAYLIST;
            prefix = "playlist";
        }
        if (renderer == null) {
            renderer = content.optJSONObject("channelInfoCardContentRenderer");
            type = CHANNEL;
            prefix = "channel";
        }
        if (renderer == null) return null;
        byte[] endpoint = CreatorOverlays.endpoint(renderer.optJSONObject("action"));
        if (endpoint == null) endpoint = CreatorOverlays.endpoint(renderer.optJSONObject("navigationEndpoint"));
        Item item = item(type, text(renderer.optJSONObject(prefix + "Title")), endpoint,
                renderer.optJSONObject(prefix + "Thumbnail"));
        if (item == null) return null;
        item.byline = text(renderer.optJSONObject("channelName"));
        item.count = type == PLAYLIST ? playlistSize(renderer) : text(renderer.optJSONObject(
                type == VIDEO ? "viewCountText" : "channelSubscriberCount"));
        item.length = text(renderer.optJSONObject("lengthString"));
        return item;
    }

    /** The size of a playlist, which may only be written over its thumbnail. */
    private static String playlistSize(JSONObject playlist) {
        for (String name : new String[] {"videoCountText", "videoCountShortText", "thumbnailText"}) {
            String size = text(playlist.optJSONObject(name));
            if (!size.isEmpty()) return size;
        }
        JSONArray overlays = playlist.optJSONArray("thumbnailOverlays");
        for (int i = 0; overlays != null && i < overlays.length(); i++) {
            for (String name : new String[] {"thumbnailOverlaySidePanelRenderer",
                    "thumbnailOverlayBottomPanelRenderer"}) {
                String size = text(child(child(overlays.optJSONObject(i), name), "text"));
                if (!size.isEmpty()) return size;
            }
        }
        return playlist.optString("videoCount", "");
    }

    /** One card of the description's list: a video, playlist, channel or link. */
    private static Item described(JSONObject card) {
        JSONObject content = child(card, "content");
        if (content == null) return null;
        String kind = "structuredDescriptionVideoLockupRenderer";
        JSONObject lockup = content.optJSONObject(kind);
        if (lockup == null) {
            kind = "structuredDescriptionPlaylistLockupRenderer";
            lockup = content.optJSONObject(kind);
        }
        if (lockup == null) lockup = content.optJSONObject("mediaLockupRenderer");
        if (lockup == null) return null;
        JSONObject navigation = lockup.optJSONObject("navigationEndpoint");
        if (navigation == null) navigation = lockup.optJSONObject("endpoint");
        JSONObject watch = child(navigation, "watchEndpoint");
        byte[] endpoint = CreatorOverlays.endpoint(navigation);
        int type = CHANNEL;
        if (watch != null) {
            type = !watch.optString("playlistId", "").isEmpty()
                    && kind.contains("Playlist") ? PLAYLIST : VIDEO;
        } else if (endpoint == null) {
            endpoint = link(child(navigation, "urlEndpoint"));
        }
        JSONObject images = lockup.optJSONObject("thumbnail");
        if (images == null) images = lockup.optJSONObject("thumbnailDetails");
        Item item = item(type, text(lockup.optJSONObject("title")), endpoint, images);
        if (item == null) return null;
        item.byline = text(lockup.optJSONObject("shortBylineText"));
        item.count = type == PLAYLIST ? playlistSize(lockup) : text(lockup.optJSONObject(
                type == VIDEO ? "metadataDetails" : "subtitle"));
        item.length = text(lockup.optJSONObject("lengthText"));
        return item;
    }

    /** A native link command, without YouTube's redirect page in front of the address. */
    private static byte[] link(JSONObject endpoint) {
        String url = endpoint == null ? "" : endpoint.optString("url", "");
        if (url.startsWith("https://www.youtube.com/redirect?")) {
            for (String part : url.substring(url.indexOf('?') + 1).split("&")) {
                if (!part.startsWith("q=")) continue;
                try {
                    url = java.net.URLDecoder.decode(part.substring(2), "UTF-8");
                } catch (Exception e) {
                    return null;
                }
            }
        }
        if (!url.startsWith("http://") && !url.startsWith("https://")) return null;
        ProtoWriter data = new ProtoWriter();
        data.writeString(1, url);
        ProtoWriter command = new ProtoWriter();
        command.writeBytes(49679253, data.toByteArray());
        return command.toByteArray();
    }

    /** The app draws no button without content, so an unknown card leads to the creator's channel. */
    private static Item ownChannel(JSONObject player, JSONObject section, String message) {
        JSONObject details = player.optJSONObject("videoDetails");
        String id = details == null ? "" : details.optString("channelId", "");
        if (id.isEmpty()) return null;
        String author = details.optString("author", "");
        ProtoWriter data = new ProtoWriter();
        data.writeString(2, id);
        ProtoWriter command = new ProtoWriter();
        command.writeBytes(48687626, data.toByteArray());
        return item(CHANNEL, author.isEmpty() ? message : author, command.toByteArray(),
                child(section, "channelAvatar"));
    }

    private static JSONObject descriptionSection(JSONObject next) {
        JSONArray panels = next == null ? null : next.optJSONArray("engagementPanels");
        for (int i = 0; panels != null && i < panels.length(); i++) {
            JSONObject description = child(child(child(panels.optJSONObject(i),
                    "engagementPanelSectionListRenderer"), "content"), "structuredDescriptionContentRenderer");
            JSONArray items = description == null ? null : description.optJSONArray("items");
            for (int j = 0; items != null && j < items.length(); j++) {
                JSONObject section = child(items.optJSONObject(j), "videoDescriptionInfocardsSectionRenderer");
                if (section != null) return section;
            }
        }
        return null;
    }

    private static boolean corrections(JSONObject card) {
        JSONObject teaser = child(child(card, "teaser"), "simpleCardTeaserRenderer");
        // The command opening the corrections panel is nested differently between answers.
        return card.toString().contains("engagement-panel-error-corrections")
                || teaser != null && "View corrections".equalsIgnoreCase(text(teaser.optJSONObject("message")));
    }

    private static JSONObject child(JSONObject object, String name) {
        return object == null ? null : object.optJSONObject(name);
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
