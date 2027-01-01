#!/usr/bin/env python3
"""Check the wire fields 14.38.53 reads for the end screen, watermark and subscriptions dot."""
from pathlib import Path
import subprocess
import tempfile

root = Path(__file__).resolve().parents[1]
src = root / "app/src/main/java/com/viitube/proxy"

object_stub = """
package org.json;
import java.util.*;
public class JSONObject {
    final Map<String, Object> values = new HashMap<String, Object>();
    public JSONObject put(String name, Object value) { values.put(name, value); return this; }
    public boolean has(String name) { return values.containsKey(name); }
    public JSONObject optJSONObject(String name) {
        Object v = values.get(name); return v instanceof JSONObject ? (JSONObject) v : null;
    }
    public JSONArray optJSONArray(String name) {
        Object v = values.get(name); return v instanceof JSONArray ? (JSONArray) v : null;
    }
    public String optString(String name, String fallback) {
        Object v = values.get(name); return v == null ? fallback : v.toString();
    }
    public int optInt(String name, int fallback) {
        Object v = values.get(name); return v instanceof Number ? ((Number) v).intValue() : fallback;
    }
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
    public JSONObject optJSONObject(int index) {
        Object v = values.get(index); return v instanceof JSONObject ? (JSONObject) v : null;
    }
}
"""
test = """
package com.viitube.proxy;
import org.json.*;
import com.viitube.proxy.proto.*;
class OverlayCheck {
    static void check(boolean value, String message) {
        if (!value) throw new AssertionError(message);
    }
    static ProtoReader find(byte[] data, int number) throws Exception {
        return field(new ProtoReader(data, 0, data.length), number);
    }
    static ProtoReader field(ProtoReader reader, int... path) throws Exception {
        for (int number : path) {
            ProtoReader next = null;
            while (next == null && reader.hasMore()) {
                int tag = reader.readTag();
                if ((tag >>> 3) == number) next = reader.readMessage();
                else reader.skip(tag);
            }
            check(next != null, "missing field " + number);
            reader = next;
        }
        return reader;
    }
    static JSONObject obj(String name, Object value) { return new JSONObject().put(name, value); }
    static JSONObject images() {
        return obj("thumbnails", new JSONArray().put(obj("url", "//example.test/a").put("width", 10)));
    }
    static JSONObject element(String style, JSONObject endpoint) {
        return obj("endscreenElementRenderer", obj("style", style).put("image", images())
                .put("title", obj("simpleText", "Title")).put("left", 0.5).put("startMs", "9000")
                .put("endMs", "20000").put("endpoint", endpoint));
    }
    public static void main(String[] args) throws Exception {
        check(CreatorOverlays.fromPlayer(new JSONObject()).length == 0, "nothing to show");
        JSONObject player = obj("annotations", new JSONArray().put(obj("playerAnnotationsExpandedRenderer",
                obj("featuredChannel", obj("watermark", images()).put("endTimeMs", "60000")))));
        byte[] data = CreatorOverlays.fromPlayer(player);
        field(find(data, 13), 49483894, 2, 6, 1);
        ProtoReader thumbnail = field(find(data, 13), 49483894, 2, 6, 1);
        int width = 0, height = 0;
        while (thumbnail.hasMore()) {
            int tag = thumbnail.readTag();
            if ((tag >>> 3) == 2) width = thumbnail.readInt32();
            else if ((tag >>> 3) == 3) height = thumbnail.readInt32();
            else thumbnail.skip(tag);
        }
        check(width == 10 && height == 40, "watermark without height remains visible");
        JSONObject watermarkPlayer = player;

        player = obj("endscreen", obj("endscreenRenderer", obj("elements", new JSONArray()
                .put(element("WEBSITE", obj("urlEndpoint", new JSONObject())))
                .put(element("VIDEO", obj("watchEndpoint", obj("videoId", "abcdefghijk")))))));
        data = CreatorOverlays.fromPlayer(player);
        check(!CreatorOverlays.present(player), "end screen alone does not suppress watermark lookup");
        byte[] combined = CreatorOverlays.fromPlayer(player, watermarkPlayer);
        field(find(combined, 13), 49483894, 2, 6, 1);
        field(find(combined, 32), 106301526, 1, 105860658);
        ProtoReader item = field(find(data, 32), 106301526, 1, 105860658);
        int style = 0;
        String video = "";
        while (item.hasMore()) {
            int tag = item.readTag();
            if ((tag >>> 3) == 1) style = item.readInt32();
            else if ((tag >>> 3) == 16) video = field(item.readMessage(), 48687757, 1).hasMore() ? "watch" : "";
            else item.skip(tag);
        }
        check(style == 1 && video.equals("watch"), "video element opens its video");
        ProtoReader channel = field(find(CreatorOverlays.fromPlayer(obj("endscreen",
                obj("endscreenRenderer", obj("elements", new JSONArray().put(element("CHANNEL",
                        obj("browseEndpoint", obj("browseId", "UCabc")))))))), 32), 106301526, 1, 105860658);
        ProtoReader label = field(channel, 15, 1);
        check(label.readTag() == 10 && label.readString().equals("View channel"),
                "native popup channel button has a label");
        ProtoReader subscribe = field(channel, 20, 55419609);
        String channelId = "";
        while (subscribe.hasMore()) {
            int tag = subscribe.readTag();
            if ((tag >>> 3) == 7) channelId = subscribe.readString();
            else subscribe.skip(tag);
        }
        check(channelId.equals("UCabc"), "popup subscription uses the featured channel");

        byte[] tab = new AndroidGuideProto.PivotBarItem.PivotBarItemRenderer().setNewContentIndicator(
                new AndroidGuideProto.PivotBarItem.PivotBarItemRenderer.NewContent().setState(1)).toByteArray();
        check(find(tab, 6).hasMore(), "dot is field 6");
    }
}
"""

with tempfile.TemporaryDirectory() as temp:
    directory = Path(temp)
    (directory / "JSONObject.java").write_text(object_stub)
    (directory / "JSONArray.java").write_text(array_stub)
    (directory / "OverlayCheck.java").write_text(test)
    (directory / "YoutubeiResponses.java").write_text(
        "package com.viitube.proxy; import com.viitube.proxy.proto.AndroidFullNextProto; "
        "class YoutubeiResponses { static AndroidFullNextProto.AuthorRendererData.SubscribeButtonData.SubContents "
        "nextSubscribeButton(String id,String count) { return new "
        "AndroidFullNextProto.AuthorRendererData.SubscribeButtonData.SubContents().setChannelId(id); } }")
    subprocess.run(["javac", "-d", str(directory), *(str(p) for p in (src / "proto").glob("*.java")),
                    str(src / "CreatorOverlays.java"), str(directory / "YoutubeiResponses.java"),
                    str(directory / "JSONObject.java"),
                    str(directory / "JSONArray.java"), str(directory / "OverlayCheck.java")], check=True)
    subprocess.run(["java", "-cp", str(directory), "com.viitube.proxy.OverlayCheck"], check=True)
print("Creator overlay checks passed")
