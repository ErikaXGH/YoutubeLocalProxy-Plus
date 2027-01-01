package com.viitube.proxy;

import com.viitube.proxy.proto.ProtoWriter;
import org.json.JSONArray;
import org.json.JSONObject;

/**
 * The creator's end screen and corner watermark, in the fields of the player answer that
 * YouTube 14.38.53 draws them from. The result is encoded fields of the player message.
 */
final class CreatorOverlays {
    private static final int STYLE_VIDEO = 1;
    private static final int STYLE_PLAYLIST = 2;
    private static final int STYLE_CHANNEL = 3;

    private CreatorOverlays() { }

    static boolean present(JSONObject player) {
        return hasWatermark(player) && child(player.optJSONObject("endscreen"), "endscreenRenderer") != null;
    }

    static boolean hasWatermark(JSONObject player) {
        JSONArray annotations = player.optJSONArray("annotations");
        for (int i = 0; annotations != null && i < annotations.length(); i++) {
            JSONObject channel = child(child(annotations.optJSONObject(i),
                    "playerAnnotationsExpandedRenderer"), "featuredChannel");
            if (thumbnails(child(channel, "watermark"), 40) != null) return true;
        }
        return false;
    }

    static byte[] fromPlayer(JSONObject player) {
        return fromPlayer(player, player);
    }

    static byte[] fromPlayer(JSONObject player, JSONObject fallback) {
        ProtoWriter fields = new ProtoWriter();
        writeWatermark(fields, (hasWatermark(player) ? player : fallback).optJSONArray("annotations"));
        JSONObject endScreen = player.optJSONObject("endscreen");
        if (child(endScreen, "endscreenRenderer") == null) endScreen = fallback.optJSONObject("endscreen");
        writeEndScreen(fields, endScreen);
        return fields.toByteArray();
    }

    private static void writeWatermark(ProtoWriter fields, JSONArray annotations) {
        if (annotations == null) return;
        for (int i = 0; i < annotations.length(); i++) {
            JSONObject annotation = annotations.optJSONObject(i);
            JSONObject renderer = child(annotation, "playerAnnotationsExpandedRenderer");
            JSONObject channel = child(renderer, "featuredChannel");
            byte[] image = thumbnails(child(channel, "watermark"), 40);
            if (image == null) continue;

            ProtoWriter featured = new ProtoWriter();
            long start = number(channel, "startTimeMs");
            long end = number(channel, "endTimeMs");
            featured.writeInt64(1, start);
            featured.writeInt64(2, end > start ? end : Integer.MAX_VALUE);
            featured.writeBytes(6, image);

            // player.annotations (13) > expanded renderer (49483894) > featured channel (2)
            fields.writeBytes(13, wrap(49483894, wrap(2, featured.toByteArray())));
            return;
        }
    }

    private static void writeEndScreen(ProtoWriter fields, JSONObject endScreen) {
        JSONObject renderer = child(endScreen, "endscreenRenderer");
        JSONArray elements = renderer == null ? null : renderer.optJSONArray("elements");
        if (elements == null) return;

        ProtoWriter list = new ProtoWriter();
        long firstStart = Long.MAX_VALUE;
        for (int i = 0; i < elements.length(); i++) {
            JSONObject element = child(elements.optJSONObject(i), "endscreenElementRenderer");
            if (element == null) continue;
            String name = element.optString("style", "");
            int style = name.equals("VIDEO") ? STYLE_VIDEO : name.equals("PLAYLIST") ? STYLE_PLAYLIST
                    : name.equals("CHANNEL") ? STYLE_CHANNEL : 0;
            byte[] image = thumbnails(child(element, "image"));
            byte[] endpoint = endpoint(child(element, "endpoint"));
            if (style == 0 || image == null || endpoint == null) continue;

            ProtoWriter item = new ProtoWriter();
            item.writeInt32(1, style);
            item.writeBytes(2, image);
            if (style == STYLE_VIDEO) {
                String duration = text(child(element, "videoDuration"));
                if (duration.isEmpty()) duration = overlayDuration(element);
                writeText(item, 4, duration);
            } else if (style == STYLE_PLAYLIST) {
                writeText(item, 5, text(child(element, "playlistLength")));
            }
            writeFloat(item, 6, element.optDouble("left", 0));
            writeFloat(item, 7, element.optDouble("width", 0));
            writeFloat(item, 8, element.optDouble("top", 0));
            writeFloat(item, 9, element.optDouble("aspectRatio", 1));
            long start = number(element, "startMs");
            item.writeInt64(10, start);
            item.writeInt64(11, number(element, "endMs"));
            writeText(item, 12, text(child(element, "title")));
            writeText(item, 13, text(child(element, "metadata")));
            writeText(item, 14, text(child(element, "callToAction")));
            String dismiss = text(child(element, "dismiss"));
            if (dismiss.isEmpty() && style == STYLE_CHANNEL) dismiss = "View channel";
            writeText(item, 15, dismiss);
            item.writeBytes(16, endpoint);
            if (style == STYLE_CHANNEL) {
                JSONObject browse = child(child(element, "endpoint"), "browseEndpoint");
                if (browse != null && !browse.optString("browseId", "").isEmpty()) {
                    item.writeBytes(20, wrap(55419609, YoutubeiResponses.nextSubscribeButton(
                            browse.optString("browseId", ""), text(child(element, "metadata"))).toByteArray()));
                }
            }

            // endscreen element wrapper (105860658)
            list.writeBytes(1, wrap(105860658, item.toByteArray()));
            firstStart = Math.min(firstStart, start);
        }
        if (firstStart == Long.MAX_VALUE) return;
        long start = number(renderer, "startMs");
        list.writeInt64(2, start > 0 ? start : firstStart);
        // player.endscreen (32) > endscreen renderer (106301526)
        fields.writeBytes(32, wrap(106301526, list.toByteArray()));
    }

    private static byte[] wrap(int field, byte[] value) {
        ProtoWriter writer = new ProtoWriter();
        writer.writeBytes(field, value);
        return writer.toByteArray();
    }

    static byte[] endpoint(JSONObject endpoint) {
        JSONObject watch = child(endpoint, "watchEndpoint");
        if (watch != null && !watch.optString("videoId", "").isEmpty()) {
            ProtoWriter data = new ProtoWriter();
            data.writeString(1, watch.optString("videoId", ""));
            String playlist = watch.optString("playlistId", "");
            if (!playlist.isEmpty()) data.writeString(2, playlist);
            return wrap(48687757, data.toByteArray());
        }
        JSONObject browse = child(endpoint, "browseEndpoint");
        if (browse == null || browse.optString("browseId", "").isEmpty()) return null;
        ProtoWriter data = new ProtoWriter();
        data.writeString(2, browse.optString("browseId", ""));
        return wrap(48687626, data.toByteArray());
    }

    private static byte[] thumbnails(JSONObject image) {
        return thumbnails(image, 0);
    }

    private static byte[] thumbnails(JSONObject image, int defaultSize) {
        JSONArray entries = image == null ? null : image.optJSONArray("thumbnails");
        if (entries == null) return null;
        ProtoWriter list = new ProtoWriter();
        boolean found = false;
        for (int i = 0; i < entries.length(); i++) {
            JSONObject entry = entries.optJSONObject(i);
            String url = entry == null ? "" : entry.optString("url", "");
            if (url.isEmpty()) continue;
            ProtoWriter thumbnail = new ProtoWriter();
            thumbnail.writeString(1, url.startsWith("//") ? "https:" + url : url);
            int width = entry.optInt("width", 0);
            int height = entry.optInt("height", 0);
            thumbnail.writeInt32(2, width > 0 ? width : defaultSize);
            thumbnail.writeInt32(3, height > 0 ? height : defaultSize);
            list.writeBytes(1, thumbnail.toByteArray());
            found = true;
        }
        return found ? list.toByteArray() : null;
    }

    private static String overlayDuration(JSONObject element) {
        JSONArray overlays = element.optJSONArray("thumbnailOverlays");
        for (int i = 0; overlays != null && i < overlays.length(); i++) {
            JSONObject status = child(overlays.optJSONObject(i), "thumbnailOverlayTimeStatusRenderer");
            if (status != null) return text(child(status, "text"));
        }
        return "";
    }

    private static void writeText(ProtoWriter writer, int field, String text) {
        if (text.isEmpty()) return;
        ProtoWriter run = new ProtoWriter();
        run.writeString(1, text);
        writer.writeBytes(field, wrap(1, run.toByteArray()));
    }

    private static void writeFloat(ProtoWriter writer, int field, double value) {
        writer.writeFixed32(field, Float.floatToIntBits((float) value));
    }

    private static long number(JSONObject object, String name) {
        try {
            return Long.parseLong(object.optString(name, "0"));
        } catch (NumberFormatException e) {
            return 0;
        }
    }

    private static JSONObject child(JSONObject object, String name) {
        return object == null ? null : object.optJSONObject(name);
    }

    private static String text(JSONObject value) {
        if (value == null) return "";
        String simple = value.optString("simpleText", "");
        if (!simple.isEmpty()) return simple;
        JSONArray runs = value.optJSONArray("runs");
        StringBuilder text = new StringBuilder();
        for (int i = 0; runs != null && i < runs.length(); i++) {
            JSONObject run = runs.optJSONObject(i);
            if (run != null) text.append(run.optString("text", ""));
        }
        return text.toString();
    }
}
