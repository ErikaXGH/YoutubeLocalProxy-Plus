package com.viitube.proxy;

import android.content.Context;
import android.content.SharedPreferences;
import com.viitube.proxy.proto.ProtoReader;
import com.viitube.proxy.proto.ProtoWriter;
import org.json.JSONObject;
import org.json.JSONArray;
import java.io.IOException;
import java.net.URLEncoder;
import java.util.ArrayList;
import java.util.HashSet;
import java.util.List;
import java.util.Set;

/** Native video-menu commands and local recommendation exclusions. */
final class VideoActions {
    private static SharedPreferences preferences;
    private static final String PREFIX = "ylp:";

    private VideoActions() { }

    static synchronized void initialize(Context context) {
        if (preferences == null) preferences = context.getSharedPreferences("video_actions", 0);
    }

    private static String scope() {
        return YouTubeAuth.signedIn() ? "account:" + YouTubeAuth.datasyncId() : "guest";
    }

    static synchronized String signature() {
        return preferences == null ? "0" : scope() + ":" + preferences.getInt(scope() + ":version", 0);
    }

    static synchronized List<InnertubeEndpoint.Video> recommendations(List<InnertubeEndpoint.Video> videos) {
        if (preferences == null) return new ArrayList<InnertubeEndpoint.Video>(videos);
        Set<String> excluded = preferences.getStringSet(scope() + ":excluded", new HashSet<String>());
        List<InnertubeEndpoint.Video> result = new ArrayList<InnertubeEndpoint.Video>();
        for (InnertubeEndpoint.Video video : videos) {
            if (!excluded.contains("video:" + video.id) && !excluded.contains("channel:" + video.channelId)) {
                result.add(video);
            }
        }
        return result;
    }

    static byte[] feedbackEndpoint(String videoId, boolean channel) {
        return endpoint(65153809, PREFIX + (channel ? "channel:" : "video:") + videoId);
    }

    static byte[] reportEndpoint(String videoId) {
        return endpoint(113762617, PREFIX + "report:" + videoId);
    }

    private static byte[] endpoint(int extension, String token) {
        ProtoWriter payload = new ProtoWriter();
        payload.writeString(1, token);
        ProtoWriter endpoint = new ProtoWriter();
        endpoint.writeBytes(extension, payload.toByteArray());
        return endpoint.toByteArray();
    }

    static byte[] watchLaterEndpoint(String videoId) {
        ProtoWriter action = new ProtoWriter();
        action.writeString(2, videoId);
        action.writeInt32(6, 1);
        ProtoWriter edit = new ProtoWriter();
        edit.writeString(1, "WL");
        edit.writeBytes(2, action.toByteArray());
        ProtoWriter endpoint = new ProtoWriter();
        endpoint.writeBytes(60666189, edit.toByteArray());
        return endpoint.toByteArray();
    }

    static byte[] answer(String path, byte[] body, Config config, Context context) throws Exception {
        if ("feedback".equals(path)) {
            initialize(context);
            List<String> tokens = parameters(body);
            if (tokens.isEmpty()) throw new IOException("Missing video feedback target");
            JSONArray upstream = new JSONArray();
            for (String token : tokens) {
                if (token.startsWith(PREFIX)) {
                    exclude(token, config, context);
                } else {
                    upstream.put(token);
                }
            }
            if (upstream.length() > 0) {
                InnertubeEndpoint.request("feedback", InnertubeEndpoint.context(config)
                        .put("feedbackTokens", upstream), config);
            }
            InnertubeEndpoint.forgetAccountLists();
            return AccountActions.DONE;
        }
        if (!"flag/get_form".equals(path) && !"flag/flag".equals(path)) return null;
        if (!YouTubeAuth.signedIn()) throw new IOException("Sign in to report a video");
        List<String> params = parameters(body);
        if (params.size() != 1 || params.get(0).isEmpty()) throw new IOException("Missing report parameters");
        String target = params.get(0);
        if ("flag/get_form".equals(path) && target.startsWith(PREFIX + "report:")) {
            String videoId = target.substring((PREFIX + "report:").length());
            if (!InnertubeEndpoint.isValidVideoId(videoId)) throw new IOException("Invalid report video");
            JSONObject watch = InnertubeEndpoint.request("next", InnertubeEndpoint.context(config)
                    .put("videoId", videoId), config);
            JSONObject report = find(watch, "getReportFormEndpoint");
            target = report == null ? "" : report.optString("params", "");
            if (target.isEmpty()) throw new IOException("YouTube did not provide a report form for this video");
        }
        if (target.startsWith(PREFIX)) throw new IOException("Invalid report submission parameters");
        return nativeReport(path, body, target, config);
    }

    private static List<String> parameters(byte[] body) throws IOException {
        List<String> values = new ArrayList<String>();
        ProtoReader reader = new ProtoReader(body, 0, body.length);
        while (reader.hasMore()) {
            int tag = reader.readTag();
            if (tag == 18) values.add(reader.readString());
            else reader.skip(tag);
        }
        return values;
    }

    private static void exclude(String token, Config config, Context context) throws Exception {
        boolean channel = token.startsWith(PREFIX + "channel:");
        String prefix = channel ? PREFIX + "channel:" : PREFIX + "video:";
        if (!token.startsWith(prefix)) throw new IOException("Unknown recommendation command");
        String videoId = token.substring(prefix.length());
        if (!InnertubeEndpoint.isValidVideoId(videoId)) throw new IOException("Invalid recommendation video");
        String target = "video:" + videoId;
        if (channel) {
            JSONObject metadata = PlayerLookup.fetchUploadMetadata(videoId, config, context);
            JSONObject details = metadata.optJSONObject("videoDetails");
            String id = details == null ? "" : details.optString("channelId", "");
            if (!id.matches("UC[A-Za-z0-9_-]{22}")) throw new IOException("Video channel unavailable");
            target = "channel:" + id;
        }
        synchronized (VideoActions.class) {
            String key = scope() + ":excluded";
            Set<String> excluded = new HashSet<String>(preferences.getStringSet(key, new HashSet<String>()));
            excluded.add(target);
            if (!preferences.edit().putStringSet(key, excluded)
                    .putInt(scope() + ":version", preferences.getInt(scope() + ":version", 0) + 1).commit()) {
                throw new IOException("Could not save recommendation preference");
            }
        }
    }

    private static JSONObject find(Object node, String key) {
        if (node instanceof JSONObject) {
            JSONObject object = (JSONObject) node;
            JSONObject result = object.optJSONObject(key);
            if (result != null) return result;
            java.util.Iterator<String> keys = object.keys();
            while (keys.hasNext()) {
                result = find(object.opt(keys.next()), key);
                if (result != null) return result;
            }
        } else if (node instanceof JSONArray) {
            JSONArray array = (JSONArray) node;
            for (int i = 0; i < array.length(); i++) {
                JSONObject result = find(array.opt(i), key);
                if (result != null) return result;
            }
        }
        return null;
    }

    private static byte[] nativeReport(String path, byte[] body, String params, Config config) throws Exception {
        JSONObject context = InnertubeEndpoint.context(config).getJSONObject("context").getJSONObject("client");
        String version = context.getString("clientVersion");
        ProtoWriter client = new ProtoWriter();
        client.writeInt32(16, 1); // WEB, authenticated with the proxy's web session.
        client.writeString(17, version);
        client.writeString(21, InnertubeEndpoint.hl(config));
        ProtoWriter requestContext = new ProtoWriter();
        requestContext.writeBytes(1, client.toByteArray());
        ProtoWriter request = new ProtoWriter();
        request.writeBytes(1, requestContext.toByteArray());
        request.writeString(2, params);
        ProtoReader reader = new ProtoReader(body, 0, body.length);
        while (reader.hasMore()) {
            int tag = reader.readTag();
            int field = tag >>> 3;
            if (field <= 2) {
                reader.skip(tag);
            } else {
                switch (tag & 7) {
                    case 0: request.writeInt64(field, reader.readInt64()); break;
                    case 1: request.writeFixed64(field, reader.readFixed64()); break;
                    case 2: request.writeBytes(field, reader.readBytes()); break;
                    case 5: request.writeFixed32(field, reader.readFixed32()); break;
                    default: throw new IOException("Unsupported report request field");
                }
            }
        }
        java.util.Map<String, String> headers = new java.util.HashMap<String, String>();
        headers.put("X-YouTube-Client-Name", "1");
        headers.put("X-YouTube-Client-Version", version);
        headers.put("X-Goog-Api-Format-Version", "1");
        headers.put("Accept", "application/x-protobuf");
        YouTubeAuth.sign(headers, "https://www.youtube.com");
        String url = "https://www.youtube.com/youtubei/v1/" + path + "?alt=proto";
        if (!config.getInnertubeApiKey().isEmpty()) {
            url += "&key=" + URLEncoder.encode(config.getInnertubeApiKey(), "UTF-8");
        }
        byte[] response = HttpClient.postBytes(url, request.toByteArray(),
                InnertubeEndpoint.DEFAULT_WEB_USER_AGENT, "application/x-protobuf", headers, 5000, 10000);
        if (response.length == 0) throw new IOException("YouTube returned an empty report response");
        ProtoReader check = new ProtoReader(response, 0, response.length);
        while (check.hasMore()) check.skip(check.readTag());
        return response;
    }
}
