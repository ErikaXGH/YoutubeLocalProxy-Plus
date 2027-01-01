package com.viitube.proxy;

import android.content.Context;
import org.json.JSONArray;
import org.json.JSONObject;
import java.net.URLEncoder;
import java.util.List;
import java.util.Map;
import java.util.HashMap;

/** The hjson suggestion format parsed by the native Android search box. */
final class SearchSuggestions {
    private SearchSuggestions() { }

    static String answer(String query, Config config, Context context) throws Exception {
        List<String> history = TasteProfile.get(context).searches(20);
        JSONArray suggestions = new JSONArray();
        for (String term : history) {
            if (query.isEmpty() || term.toLowerCase(java.util.Locale.US)
                    .startsWith(query.toLowerCase(java.util.Locale.US))) {
                suggestions.put(historyRow(term));
            }
        }
        if (!query.isEmpty()) {
            Map<String, String> headers = new HashMap<String, String>();
            if (YouTubeAuth.signedIn()) YouTubeAuth.sign(headers, "https://www.youtube.com");
            String url = "https://www.youtube.com/complete/search?client=youtube&ds=yt&hjson=t"
                    + "&hl=" + URLEncoder.encode(InnertubeEndpoint.hl(config), "UTF-8")
                    + "&q=" + URLEncoder.encode(query, "UTF-8");
            String response = HttpClient.getUrl(url, InnertubeEndpoint.DEFAULT_WEB_USER_AGENT,
                    headers, 3000, 5000);
            int start = response.indexOf('[');
            if (start < 0) throw new java.io.IOException("YouTube returned invalid search suggestions");
            JSONArray upstream = new JSONArray(response.substring(start)).getJSONArray(1);
            for (int i = 0; i < upstream.length() && suggestions.length() < 20; i++) {
                JSONArray row = upstream.getJSONArray(i);
                String term = row.getString(0);
                if (!history.contains(term)) suggestions.put(row);
            }
        }
        return new JSONArray().put(query).put(suggestions).put(new JSONObject()).toString();
    }

    static JSONArray historyRow(String query) throws Exception {
        return new JSONArray().put(android.text.TextUtils.htmlEncode(query)).put(35)
                .put(new JSONArray().put(35)).put(new JSONObject());
    }
}
