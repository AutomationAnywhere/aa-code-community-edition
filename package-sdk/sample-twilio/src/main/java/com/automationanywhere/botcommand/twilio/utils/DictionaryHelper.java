package com.automationanywhere.botcommand.twilio.utils;

import com.automationanywhere.botcommand.data.Value;
import com.automationanywhere.botcommand.data.impl.DictionaryValue;
import com.automationanywhere.botcommand.data.impl.StringValue;

import java.util.LinkedHashMap;
import java.util.Map;

/**
 * Every action returns the same envelope: {@code status}, {@code http_status}, action-specific
 * fields, {@code json} (the raw response), {@code elapsed_ms}, and the three error fields. Bot
 * authors can rely on those keys existing no matter which action produced the dictionary.
 */
public final class DictionaryHelper {

    private DictionaryHelper() {}

    public static DictionaryValue success(TwilioResponse r, Map<String, String> fields) {
        return build("success", r.status(), fields, r.body(), r.elapsedMs(), "", "", "");
    }

    public static DictionaryValue error(TwilioResponse r, Map<String, String> fields, String message) {
        return build("error", r.status(), fields, r.body(), r.elapsedMs(), r.errorCode(), message, r.errorMoreInfo());
    }

    public static DictionaryValue failure(String message, long elapsedMs) {
        return build("error", 0, new LinkedHashMap<>(), "", elapsedMs, "", message, "");
    }

    /** For actions that never touch the network (TwiML builders, signature validation). */
    public static DictionaryValue local(Map<String, String> fields) {
        return build("success", 0, fields, "", 0, "", "", "");
    }

    private static DictionaryValue build(String status, int http, Map<String, String> fields, String json,
                                         long elapsed, String code, String message, String moreInfo) {
        Map<String, Value> out = new LinkedHashMap<>();
        out.put("status", new StringValue(status));
        out.put("http_status", new StringValue(String.valueOf(http)));
        for (Map.Entry<String, String> e : fields.entrySet()) {
            out.put(e.getKey(), new StringValue(e.getValue() == null ? "" : e.getValue()));
        }
        out.put("json", new StringValue(json == null ? "" : json));
        out.put("elapsed_ms", new StringValue(String.valueOf(elapsed)));
        out.put("error_code", new StringValue(code));
        out.put("error_message", new StringValue(message));
        out.put("error_more_info", new StringValue(moreInfo));
        return new DictionaryValue(out);
    }
}
