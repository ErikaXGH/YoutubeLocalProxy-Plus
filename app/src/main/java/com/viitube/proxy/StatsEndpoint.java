package com.viitube.proxy;

import android.content.Context;

import fi.iki.elonen.NanoHTTPD;

import java.util.Map;

/** GET /proxy/stats: the player's playback and watchtime pings. */
public class StatsEndpoint implements Endpoint {

    @Override
    public NanoHTTPD.Response handle(NanoHTTPD.IHTTPSession session, String[] pathParams,
                                     Config config, Context context) throws Exception {
        Map<String, String> params = session.getParms();
        WatchProgress.ping(params.get("docid"), params.get("et"), params.get("cmt"),
                params.get("len"));
        return NanoHTTPD.newFixedLengthResponse(NanoHTTPD.Response.Status.NO_CONTENT,
                "text/plain", "");
    }
}
