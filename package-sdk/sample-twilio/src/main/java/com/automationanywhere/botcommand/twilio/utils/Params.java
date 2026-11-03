package com.automationanywhere.botcommand.twilio.utils;

import java.net.URLEncoder;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

/**
 * Ordered, repeatable form/query parameters. Blank values are skipped so actions can add every
 * optional field unconditionally and only the ones the bot author filled in reach Twilio.
 */
public final class Params {

    private final Map<String, List<String>> values = new LinkedHashMap<>();

    public Params add(String name, String value) {
        if (value != null && !value.trim().isEmpty()) {
            values.computeIfAbsent(name, k -> new ArrayList<>()).add(value.trim());
        }
        return this;
    }

    /** Adds the value exactly as given (no trim), for message bodies where whitespace matters. */
    public Params addRaw(String name, String value) {
        if (value != null && !value.isEmpty()) {
            values.computeIfAbsent(name, k -> new ArrayList<>()).add(value);
        }
        return this;
    }

    /** Adds the parameter even when empty (e.g. Body="" to redact a message). */
    public Params addAlways(String name, String value) {
        values.computeIfAbsent(name, k -> new ArrayList<>()).add(value == null ? "" : value);
        return this;
    }

    public Params add(String name, Boolean value) {
        if (value != null) {
            values.computeIfAbsent(name, k -> new ArrayList<>()).add(value ? "true" : "false");
        }
        return this;
    }

    public Params add(String name, Double value) {
        if (value != null) {
            values.computeIfAbsent(name, k -> new ArrayList<>()).add(String.valueOf(value.longValue()));
        }
        return this;
    }

    /** Adds one parameter per non-blank line (e.g. several MediaUrl values). */
    public Params addLines(String name, String multiline) {
        if (multiline != null) {
            for (String line : multiline.split("\\r?\\n")) {
                add(name, line);
            }
        }
        return this;
    }

    public boolean isEmpty() {
        return values.isEmpty();
    }

    public Map<String, List<String>> asMap() {
        return values;
    }

    public String encode() {
        StringBuilder sb = new StringBuilder();
        for (Map.Entry<String, List<String>> e : values.entrySet()) {
            for (String v : e.getValue()) {
                if (sb.length() > 0) {
                    sb.append('&');
                }
                sb.append(URLEncoder.encode(e.getKey(), StandardCharsets.UTF_8))
                        .append('=')
                        .append(URLEncoder.encode(v, StandardCharsets.UTF_8));
            }
        }
        return sb.toString();
    }
}
