package com.automationanywhere.botcommand.twilio.utils;

import com.google.gson.JsonElement;
import com.google.gson.JsonObject;

import java.util.LinkedHashMap;
import java.util.Map;

/**
 * What an action wants to hand back: the Twilio response plus the handful of fields worth exposing
 * as first-class dictionary keys so bot authors don't have to parse JSON for the common cases.
 */
public final class Result {

    private final TwilioResponse response;
    private final Map<String, String> fields = new LinkedHashMap<>();

    private Result(TwilioResponse response) {
        this.response = response;
    }

    public static Result of(TwilioResponse response) {
        return new Result(response);
    }

    /**
     * Copies the named top-level members of the JSON response into result fields. Twilio members whose
     * names collide with the envelope ({@code status}, {@code error_code}, ...) are prefixed with
     * {@code twilio_} so the envelope's own success/error flags are never overwritten.
     */
    public Result pick(String... keys) {
        JsonObject o = response.object();
        for (String k : keys) {
            fields.put(RESERVED.contains(k) ? "twilio_" + k : k, Json.str(o, k));
        }
        return this;
    }

    private static final java.util.Set<String> RESERVED = new java.util.HashSet<>(java.util.Arrays.asList(
            "status", "http_status", "json", "elapsed_ms", "error_code", "error_message", "error_more_info"));

    /** Exposes a paginated list: {@code items} (JSON array), {@code count}, {@code truncated}. */
    public Result list(String arrayKey) {
        JsonObject o = response.object();
        JsonElement arr = o == null ? null : o.get(arrayKey);
        fields.put("items", arr == null ? "[]" : arr.toString());
        fields.put("count", Json.str(o, "count"));
        fields.put("truncated", Json.str(o, "truncated"));
        return this;
    }

    public Result put(String key, String value) {
        fields.put(key, value == null ? "" : value);
        return this;
    }

    public TwilioResponse response() { return response; }
    public Map<String, String> fields() { return fields; }
}
