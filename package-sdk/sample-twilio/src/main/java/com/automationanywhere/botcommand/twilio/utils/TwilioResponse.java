package com.automationanywhere.botcommand.twilio.utils;

import com.google.gson.JsonElement;
import com.google.gson.JsonObject;
import com.google.gson.JsonParser;

import java.util.Map;

/** One HTTP exchange with Twilio: status, raw body, headers, and a lazily parsed JSON view. */
public final class TwilioResponse {

    private final int status;
    private final String body;
    private final Map<String, String> headers;
    private final long elapsedMs;
    private JsonElement json;
    private boolean parsed;

    public TwilioResponse(int status, String body, Map<String, String> headers, long elapsedMs) {
        this.status = status;
        this.body = body == null ? "" : body;
        this.headers = headers;
        this.elapsedMs = elapsedMs;
    }

    public int status() { return status; }
    public String body() { return body; }
    public long elapsedMs() { return elapsedMs; }
    public boolean ok() { return status >= 200 && status < 300; }

    public String header(String name) {
        return headers == null ? null : headers.get(name.toLowerCase());
    }

    /** Parsed JSON body, or null when the body is empty (e.g. 204 on DELETE) or not JSON. */
    public synchronized JsonElement json() {
        if (!parsed) {
            parsed = true;
            try {
                json = body.trim().isEmpty() ? null : JsonParser.parseString(body);
            } catch (RuntimeException e) {
                json = null;
            }
        }
        return json;
    }

    public JsonObject object() {
        JsonElement e = json();
        return e != null && e.isJsonObject() ? e.getAsJsonObject() : null;
    }

    /** Twilio error code ("code"), or "" when the body carries none. */
    public String errorCode() { return Json.str(object(), "code"); }

    public String errorMessage() {
        String m = Json.str(object(), "message");
        if (m.isEmpty()) {
            m = Json.str(object(), "detail");
        }
        return m;
    }

    public String errorMoreInfo() { return Json.str(object(), "more_info"); }
}
