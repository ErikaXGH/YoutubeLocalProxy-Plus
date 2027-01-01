package com.viitube.proxy;

import java.util.regex.Matcher;
import java.util.regex.Pattern;

final class SubscriberCount {
    private static final Pattern EXACT = Pattern.compile(
            "^\\s*([0-9]{1,3}(?:[, \\u00a0\\u202f][0-9]{3})+|[0-9]+)"
                    + "(?:\\s+subscribers?)?\\s*$", Pattern.CASE_INSENSITIVE);

    private SubscriberCount() {}

    /** Returns -1 for abbreviated, unknown or unrecognized counts. */
    static long exact(String text) {
        if (text == null) return -1;
        Matcher match = EXACT.matcher(text);
        if (!match.matches()) return -1;
        try {
            return Long.parseLong(match.group(1).replaceAll("[, \\u00a0\\u202f]", ""));
        } catch (NumberFormatException e) {
            return -1;
        }
    }

    static String preferExact(String header, String about) {
        if (about == null || about.trim().isEmpty()) return header;
        if (header == null || header.trim().isEmpty()
                || (exact(header) < 0 && exact(about) >= 0)) return about;
        return header;
    }
}
