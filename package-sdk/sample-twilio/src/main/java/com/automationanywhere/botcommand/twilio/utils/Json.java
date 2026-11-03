package com.automationanywhere.botcommand.twilio.utils;

import com.google.gson.JsonElement;
import com.google.gson.JsonObject;
import com.google.gson.JsonParser;
import com.google.gson.JsonPrimitive;

/** Small null-safe helpers over Gson. */
public final class Json {

    private Json() {}

    /** Top-level member as text: primitives unquoted, objects/arrays as compact JSON, null as "". */
    public static String str(JsonObject o, String key) {
        if (o == null || !o.has(key)) {
            return "";
        }
        return asText(o.get(key));
    }

    public static String asText(JsonElement e) {
        if (e == null || e.isJsonNull()) {
            return "";
        }
        if (e.isJsonPrimitive()) {
            JsonPrimitive p = e.getAsJsonPrimitive();
            return p.getAsString();
        }
        return e.toString();
    }

    /** Validates that text is JSON of the expected shape and returns it, or throws a friendly error. */
    public static JsonElement parseOrFail(String label, String text) {
        try {
            return JsonParser.parseString(text);
        } catch (RuntimeException e) {
            throw new IllegalArgumentException(label + " is not valid JSON: " + e.getMessage());
        }
    }
}
