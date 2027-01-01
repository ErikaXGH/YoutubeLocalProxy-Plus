package com.viitube.proxy;

import java.math.BigDecimal;
import java.math.RoundingMode;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

final class SubscriberCount {
    private static final Pattern EXACT = Pattern.compile(
            "^\\s*([0-9]{1,3}(?:[, \\u00a0\\u202f][0-9]{3})+|[0-9]+)"
                    + "(?:\\s+(?:subscribers?|subskrybent(?:\\u00f3w|a|y)?))?\\s*$",
            Pattern.CASE_INSENSITIVE);
    private static final Pattern ABBREVIATED = Pattern.compile(
            "^\\s*([0-9]+(?:[.,][0-9]+)?)\\s*(k|mld|mln|m|b|tys\\.?)(?![\\p{L}])",
            Pattern.CASE_INSENSITIVE);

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

    /** Expands the displayed number; abbreviated upstream counts remain rounded estimates. */
    static long displayed(String text) {
        long exact = exact(text);
        if (exact >= 0 || text == null) return exact;
        Matcher match = ABBREVIATED.matcher(text);
        if (!match.find()) return -1;
        String suffix = match.group(2).toLowerCase(java.util.Locale.US);
        long scale = "b".equals(suffix) || "mld".equals(suffix) ? 1_000_000_000L
                : "m".equals(suffix) || "mln".equals(suffix) ? 1_000_000L : 1_000L;
        try {
            return new BigDecimal(match.group(1).replace(',', '.'))
                    .multiply(BigDecimal.valueOf(scale)).setScale(0, RoundingMode.HALF_UP).longValueExact();
        } catch (ArithmeticException | NumberFormatException e) {
            return -1;
        }
    }
}
