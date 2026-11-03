package com.automationanywhere.botcommand.twilio.utils;

import java.util.regex.Pattern;

/**
 * Input checks shared by actions. Every identifier that is placed into a URL path goes through
 * {@link #sid} so a bot variable can never smuggle "../" or another host into a request that
 * carries the account credentials.
 */
public final class Validate {

    private static final Pattern SID_BODY = Pattern.compile("[0-9a-fA-F]{32}");
    private static final Pattern PRODUCT = Pattern.compile("[a-z0-9][a-z0-9-]{0,40}");

    private Validate() {}

    public static String required(String label, String value) {
        if (value == null || value.trim().isEmpty()) {
            throw new IllegalArgumentException(label + " is required.");
        }
        return value.trim();
    }

    /** A Twilio SID: two-letter prefix (one of {@code prefixes}) plus 32 hex characters. */
    public static String sid(String label, String value, String... prefixes) {
        String v = required(label, value);
        if (v.length() == 34) {
            String p = v.substring(0, 2);
            for (String allowed : prefixes) {
                if (allowed.equalsIgnoreCase(p) && SID_BODY.matcher(v.substring(2)).matches()) {
                    return v;
                }
            }
        }
        throw new IllegalArgumentException(label + " must be a Twilio SID starting with "
                + String.join(" or ", prefixes) + " followed by 32 hex characters, but was '" + abbreviate(v) + "'.");
    }

    /** Hostname label for a Twilio product (api, verify, lookups, ...). */
    public static String product(String value) {
        String v = required("Product", value).toLowerCase();
        if (!PRODUCT.matcher(v).matches()) {
            throw new IllegalArgumentException("Product must be a Twilio product subdomain such as 'api', 'verify' or 'lookups', but was '" + abbreviate(v) + "'.");
        }
        return v;
    }

    /** Page limit helper: null/<=0 falls back to {@code def}; capped at {@code max}. */
    public static int limit(Double value, int def, int max) {
        if (value == null || value <= 0) {
            return def;
        }
        return (int) Math.min(value.longValue(), max);
    }

    public static boolean blank(String s) {
        return s == null || s.trim().isEmpty();
    }

    public static String orEmpty(String s) {
        return s == null ? "" : s.trim();
    }

    /** A URL path segment (phone numbers, country codes, service names) that must not alter the path. */
    public static String segment(String label, String value) {
        String v = required(label, value);
        if (v.contains("/") || v.contains("?") || v.contains("#") || v.contains("\\") || v.contains("..")) {
            throw new IllegalArgumentException(label + " contains characters that are not allowed in a Twilio resource identifier: '" + abbreviate(v) + "'.");
        }
        return v;
    }

    private static String abbreviate(String v) {
        return v.length() > 40 ? v.substring(0, 40) + "..." : v;
    }
}
