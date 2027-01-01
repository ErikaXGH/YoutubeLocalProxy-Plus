#!/usr/bin/env python3
"""Check native history rows, video menu endpoints, exclusions and report forwarding."""
from pathlib import Path
import subprocess
import tempfile

root = Path(__file__).resolve().parents[1]
sources = root / "app/src/main/java"
stubs = {
    "org/json/JSONObject.java": r"""
package org.json;
import java.util.*;
public class JSONObject {
    final Map<String,Object> values = new LinkedHashMap<>();
    public JSONObject put(String key,Object value) { values.put(key,value); return this; }
    public Object opt(String key) { return values.get(key); }
    public Iterator<String> keys() { return values.keySet().iterator(); }
    public JSONObject optJSONObject(String key) { Object v=opt(key); return v instanceof JSONObject?(JSONObject)v:null; }
    public JSONObject getJSONObject(String key) { return optJSONObject(key); }
    public String optString(String key,String fallback) { Object v=opt(key); return v instanceof String?(String)v:fallback; }
    public String getString(String key) { return optString(key,""); }
    public String toString() { return encode(values); }
    static String encode(Object value) {
        if (value instanceof JSONObject || value instanceof JSONArray) return value.toString();
        if (value instanceof Map) {
            StringJoiner out=new StringJoiner(",","{","}");
            for (Map.Entry<?,?> entry:((Map<?,?>)value).entrySet())
                out.add(encode(entry.getKey())+":"+encode(entry.getValue()));
            return out.toString();
        }
        if (value instanceof List) {
            StringJoiner out=new StringJoiner(",","[","]");
            for (Object item:(List<?>)value) out.add(encode(item));
            return out.toString();
        }
        if (value instanceof String) return "\""+((String)value).replace("\\","\\\\").replace("\"","\\\"")+"\"";
        return String.valueOf(value);
    }
}
""",
    "org/json/JSONArray.java": """
package org.json;
import java.util.*;
public class JSONArray {
    static final Map<String,List<Object>> encoded=new HashMap<>();
    final List<Object> values=new ArrayList<>();
    public JSONArray() {}
    public JSONArray(String text) { values.addAll(encoded.get(text)); }
    public JSONArray put(Object value) { values.add(value); return this; }
    public Object opt(int i) { return values.get(i); }
    public int length() { return values.size(); }
    public JSONArray getJSONArray(int i) { return (JSONArray)opt(i); }
    public JSONObject optJSONObject(int i) { Object v=opt(i); return v instanceof JSONObject?(JSONObject)v:null; }
    public String getString(int i) { return (String)opt(i); }
    public String toString() { String text=JSONObject.encode(values); encoded.put(text,new ArrayList<>(values)); return text; }
}
""",
    "android/content/SharedPreferences.java": """
package android.content;
import java.util.*;
public interface SharedPreferences {
    Set<String> getStringSet(String key,Set<String> fallback);
    int getInt(String key,int fallback);
    Editor edit();
    interface Editor { Editor putStringSet(String key,Set<String> values); Editor putInt(String key,int value); boolean commit(); }
}
""",
    "android/content/Context.java": """
package android.content;
import java.util.*;
public class Context {
    public final Prefs prefs=new Prefs();
    public SharedPreferences getSharedPreferences(String name,int mode) { return prefs; }
    public static class Prefs implements SharedPreferences,SharedPreferences.Editor {
        final Map<String,Object> data=new HashMap<>(), pending=new HashMap<>();
        public boolean fail;
        public Set<String> getStringSet(String key,Set<String> fallback) {
            Object v=data.get(key);
            if (!(v instanceof Set)) return fallback;
            Set<String> result=new HashSet<>();
            for (Object item:(Set<?>)v) result.add((String)item);
            return result;
        }
        public int getInt(String key,int fallback) { Object v=data.get(key); return v instanceof Integer?(Integer)v:fallback; }
        public Editor edit() { pending.clear(); return this; }
        public Editor putStringSet(String key,Set<String> value) { pending.put(key,new HashSet<>(value)); return this; }
        public Editor putInt(String key,int value) { pending.put(key,value); return this; }
        public boolean commit() { if (fail) return false; data.putAll(pending); return true; }
    }
}
""",
    "android/text/TextUtils.java": """
package android.text;
public class TextUtils {
    public static String htmlEncode(String s) {
        return s.replace("&","&amp;").replace("<","&lt;").replace(">","&gt;").replace("\\\"","&quot;");
    }
}
""",
    "com/viitube/proxy/NativeSearchMenusCheck.java": """
package com.viitube.proxy;
import android.content.*;
import com.viitube.proxy.proto.*;
import org.json.*;
import java.util.*;
class Config { String getInnertubeApiKey() { return ""; } }
class YouTubeAuth {
    static boolean signed;
    static String account="one";
    static boolean signedIn() { return signed; }
    static String datasyncId() { return account; }
    static void sign(Map<String,String> headers,String origin) { headers.put("Authorization","test-session"); }
}
class TasteProfile {
    static final TasteProfile instance=new TasteProfile();
    static final List<String> history=new ArrayList<>();
    static TasteProfile get(Context context) { return instance; }
    List<String> searches(int limit) { return history; }
}
class InnertubeEndpoint {
    static final String DEFAULT_WEB_USER_AGENT="test";
    static int calls;
    static JSONObject form;
    static boolean isValidVideoId(String id) { return id.matches("[A-Za-z0-9_-]{11}"); }
    static String hl(Config c) { return "en"; }
    static JSONObject context(Config c) {
        return new JSONObject().put("context",new JSONObject().put("client",
            new JSONObject().put("clientVersion","2.20261222.00.00")));
    }
    static JSONObject request(String path,JSONObject payload,Config c) {
        calls++;
        return path.equals("next")?form:new JSONObject();
    }
    static void forgetAccountLists() {}
    static class Video {
        String id,channelId;
        Video(String id,String channel) { this.id=id; channelId=channel; }
    }
}
class PlayerLookup {
    static JSONObject fetchUploadMetadata(String id,Config config,Context context) {
        return new JSONObject().put("videoDetails",new JSONObject().put("channelId","UC1111111111111111111111"));
    }
}
class AccountActions { static final byte[] DONE={(byte)0xc0,0x3e,0}; }
class HttpClient {
    static String url, suggestions;
    static Map<String,String> headers;
    static byte[] request,response=AccountActions.DONE;
    static int reports;
    static String getUrl(String u,String agent,Map<String,String> h,int c,int r) {
        url=u; headers=h; return suggestions;
    }
    static byte[] postBytes(String u,byte[] body,String agent,String type,Map<String,String> h,int c,int r) {
        url=u; request=body; headers=h; reports++; return response;
    }
}
public class NativeSearchMenusCheck {
    static void check(boolean value,String message) { if(!value) throw new AssertionError(message); }
    static ProtoReader field(byte[] bytes,int field) throws Exception {
        ProtoReader reader=new ProtoReader(bytes,0,bytes.length);
        while(reader.hasMore()) { int tag=reader.readTag(); if((tag>>>3)==field) return reader.readMessage(); reader.skip(tag); }
        throw new AssertionError("missing field "+field);
    }
    static String token(byte[] bytes,int extension) throws Exception {
        ProtoReader reader=field(bytes,extension);
        check(reader.readTag()==10,"native token field"); return reader.readString();
    }
    static byte[] request(String params) {
        ProtoWriter writer=new ProtoWriter(); writer.writeString(2,params); return writer.toByteArray();
    }
    static void fails(String path,byte[] body,Config config,Context context) throws Exception {
        try { VideoActions.answer(path,body,config,context); throw new AssertionError("expected failure"); }
        catch(java.io.IOException expected) {}
    }
    public static void main(String[] args) throws Exception {
        Config config=new Config(); Context context=new Context();
        TasteProfile.history.add("music"); TasteProfile.history.add("cats & dogs");
        for(boolean signed:new boolean[]{false,true}) {
            YouTubeAuth.signed=signed;
            JSONArray history=new JSONArray(SearchSuggestions.answer("",config,context)).getJSONArray(1);
            check(history.length()==2,"history available signed in and out");
            JSONArray row=history.getJSONArray(0);
            check(row.getString(0).equals("music") && row.opt(1).equals(35)
                && row.getJSONArray(2).opt(0).equals(35),"native history icon and styling type");
            check(history.getJSONArray(1).getString(0).equals("cats &amp; dogs"),"history HTML escaping");
        }
        HttpClient.suggestions=")]}'\\n"+new JSONArray().put("mu").put(new JSONArray()
            .put(new JSONArray().put("music").put(0).put(new JSONArray()))
            .put(new JSONArray().put("musicals").put(0).put(new JSONArray()))).toString();
        JSONArray typed=new JSONArray(SearchSuggestions.answer("mu",config,context)).getJSONArray(1);
        check(typed.length()==2 && typed.getJSONArray(0).opt(1).equals(35),"history first without duplicate suggestion");
        check(typed.getJSONArray(1).getString(0).equals("musicals") && HttpClient.headers.containsKey("Authorization"),
            "signed-in suggestions use proxy session");
        String id="aaaaaaaaaaa", channel="UC1111111111111111111111";
        check(token(VideoActions.feedbackEndpoint(id,false),65153809).equals("ylp:video:"+id),"native not interested endpoint");
        check(token(VideoActions.feedbackEndpoint(id,true),65153809).equals("ylp:channel:"+id),"native don't recommend endpoint");
        check(token(VideoActions.reportEndpoint(id),113762617).equals("ylp:report:"+id),"native report form endpoint");
        ProtoReader edit=field(VideoActions.watchLaterEndpoint(id),60666189);
        check(edit.readTag()==10 && edit.readString().equals("WL"),"direct native Watch later playlist");
        check(edit.readTag()==18,"playlist action"); ProtoReader action=edit.readMessage();
        check(action.readTag()==18 && action.readString().equals(id) && action.readTag()==48 && action.readInt32()==1,
            "Watch later add action");
        check(HttpClient.reports==0,"building a menu never submits a report");
        List<InnertubeEndpoint.Video> videos=Arrays.asList(new InnertubeEndpoint.Video(id,channel),
            new InnertubeEndpoint.Video("bbbbbbbbbbb",channel),new InnertubeEndpoint.Video("ccccccccccc","UC2222222222222222222222"));
        check(VideoActions.recommendations(videos).size()==3,"uninitialized filtering does not lose videos");
        VideoActions.initialize(context);
        String before=VideoActions.signature();
        VideoActions.answer("feedback",request("ylp:video:"+id),config,context);
        check(VideoActions.recommendations(videos).size()==2 && !before.equals(VideoActions.signature()),"video exclusion and cache invalidation");
        VideoActions.answer("feedback",request("ylp:channel:"+id),config,context);
        check(VideoActions.recommendations(videos).size()==1,"channel exclusion covers all creator videos");
        YouTubeAuth.account="two";
        check(VideoActions.recommendations(videos).size()==3,"different signed-in account isolation");
        YouTubeAuth.signed=false;
        check(VideoActions.recommendations(videos).size()==3,"guest isolation");
        context.prefs.fail=true;
        fails("feedback",request("ylp:video:"+id),config,context);
        check(VideoActions.recommendations(videos).size()==3,"failed persistence never reports success");
        context.prefs.fail=false;
        fails("feedback",request("ylp:video:bad"),config,context);
        fails("flag/get_form",request("ylp:report:"+id),config,context);
        YouTubeAuth.signed=true;
        InnertubeEndpoint.form=new JSONObject().put("menu",new JSONObject()
            .put("getReportFormEndpoint",new JSONObject().put("params","youtube-form-params")));
        VideoActions.answer("flag/get_form",request("ylp:report:"+id),config,context);
        ProtoReader report=new ProtoReader(HttpClient.request,0,HttpClient.request.length);
        check(report.readTag()==10,"WEB context"); report.readMessage();
        check(report.readTag()==18 && report.readString().equals("youtube-form-params"),"real YouTube report params, not stand-in target");
        check(HttpClient.url.contains("flag/get_form?alt=proto") && HttpClient.reports==1,"native form, no report yet");
        ProtoWriter submission=new ProtoWriter(); submission.writeString(2,"selected-reason");
        submission.writeString(4,"user's report details");
        VideoActions.answer("flag/flag",submission.toByteArray(),config,context);
        report=new ProtoReader(HttpClient.request,0,HttpClient.request.length);
        report.readTag(); report.readMessage(); report.readTag(); report.readString();
        check(report.readTag()==34 && report.readString().equals("user's report details"),
            "native submission retains user-entered details");
        HttpClient.response="{}".getBytes("UTF-8");
        fails("flag/get_form",request("ylp:report:"+id),config,context);
        InnertubeEndpoint.form=new JSONObject();
        fails("flag/get_form",request("ylp:report:"+id),config,context);
    }
}
""",
}

with tempfile.TemporaryDirectory() as directory:
    directory = Path(directory)
    paths = []
    for name, text in stubs.items():
        path = directory / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
        paths.append(str(path))
    paths += [str(sources / "com/viitube/proxy" / name) for name in (
        "SearchSuggestions.java", "VideoActions.java", "proto/ProtoReader.java",
        "proto/ProtoWriter.java", "proto/ProtoMessage.java")]
    subprocess.run(["javac", "-d", str(directory), *paths], check=True)
    subprocess.run(["java", "-cp", str(directory), "com.viitube.proxy.NativeSearchMenusCheck"], check=True)
print("Native search history and video action checks passed")
