package com.viitube.proxy;

import com.viitube.proxy.proto.ProtoWriter;

import java.io.File;
import java.io.FileInputStream;
import java.io.FileOutputStream;
import java.util.LinkedHashMap;
import java.util.Map;

/**
 * How far each video was watched on this phone, for the red bar under its thumbnail. The app's
 * watch pings come to the proxy instead of YouTube, so YouTube does not learn of these views.
 */
final class WatchProgress {
    private static final int MAX_VIDEOS = 500;
    private static final Map<String, Integer> WATCHED = new LinkedHashMap<String, Integer>();
    private static File file;

    private WatchProgress() { }

    static synchronized void init(File store) {
        if (file != null) return;
        file = store;
        try {
            byte[] data = new byte[(int) store.length()];
            FileInputStream input = new FileInputStream(store);
            try {
                new java.io.DataInputStream(input).readFully(data);
            } finally {
                input.close();
            }
            for (String line : new String(data, "UTF-8").split("\n")) {
                String[] parts = line.split(" ");
                if (parts.length == 2) WATCHED.put(parts[0], Integer.parseInt(parts[1]));
            }
        } catch (Exception ignored) {
            // Nothing has been watched yet.
        }
    }

    /**
     * Takes one watch ping: the latest position in {@code et}, or {@code cmt}, out of {@code len}.
     * A ping from the very start is ignored, so reopening a video does not clear its bar.
     */
    static void ping(String videoId, String et, String cmt, String len) {
        String position = et == null || et.isEmpty() ? cmt
                : et.substring(et.lastIndexOf(',') + 1);
        if (videoId == null || !videoId.matches("[A-Za-z0-9_-]{1,64}")
                || position == null || len == null) return;
        try {
            double seconds = Double.parseDouble(position);
            double length = Double.parseDouble(len);
            if (seconds < 1 || length <= 0) return;
            record(videoId, (int) Math.max(1, Math.min(100, Math.round(seconds * 100 / length))));
        } catch (NumberFormatException ignored) {
            // A ping without a usable position says nothing.
        }
    }

    private static synchronized void record(String videoId, int percent) {
        WATCHED.remove(videoId);
        WATCHED.put(videoId, percent);
        while (WATCHED.size() > MAX_VIDEOS) WATCHED.remove(WATCHED.keySet().iterator().next());
        write();
    }

    static synchronized void forget() {
        WATCHED.clear();
        write();
    }

    /** This phone's position, otherwise the one YouTube reported; 0 draws no bar. */
    static synchronized int percent(String videoId, int reported) {
        Integer local = WATCHED.get(videoId);
        return local != null ? local : Math.max(0, Math.min(100, reported));
    }

    /** The native resume-playback thumbnail overlay, or null for an unwatched video. */
    static byte[] overlay(String videoId, int reported) {
        return overlay(videoId, reported, false);
    }

    static byte[] overlay(String videoId, int reported, boolean account) {
        int percent = account ? Math.max(0, Math.min(100, reported)) : percent(videoId, reported);
        if (percent == 0) return null;
        ProtoWriter resume = new ProtoWriter();
        resume.writeInt32(1, percent);
        ProtoWriter overlay = new ProtoWriter();
        overlay.writeBytes(110282477, resume.toByteArray());
        return overlay.toByteArray();
    }

    private static void write() {
        if (file == null) return;
        StringBuilder lines = new StringBuilder();
        for (Map.Entry<String, Integer> entry : WATCHED.entrySet()) {
            lines.append(entry.getKey()).append(' ').append(entry.getValue()).append('\n');
        }
        try {
            FileOutputStream output = new FileOutputStream(file);
            try {
                output.write(lines.toString().getBytes("UTF-8"));
            } finally {
                output.close();
            }
        } catch (Exception ignored) {
            // The bars are still right until the proxy restarts.
        }
    }
}
