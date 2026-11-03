package com.automationanywhere.botcommand.__pkg__;

import com.automationanywhere.botcommand.data.Value;
import com.automationanywhere.botcommand.data.impl.DictionaryValue;
import com.automationanywhere.botcommand.data.impl.StringValue;
import com.automationanywhere.botcommand.exception.BotCommandException;
import com.automationanywhere.botcommand.__pkg__.utils.Connection;
import com.automationanywhere.commandsdk.annotations.*;
import com.automationanywhere.commandsdk.annotations.rules.NotEmpty;
import com.automationanywhere.commandsdk.model.AllowedTarget;
import com.automationanywhere.commandsdk.model.AttributeType;
import com.automationanywhere.commandsdk.model.DataType;
import com.google.gson.JsonArray;
import com.google.gson.JsonElement;
import com.google.gson.JsonObject;
import com.google.gson.JsonParser;

import java.io.InputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.nio.charset.StandardCharsets;
import java.util.LinkedHashMap;
import java.util.Map;

/**
 * Example read action -- the reason to build a package at all: call the API, PARSE the JSON here, and hand the bot a
 * clean dictionary (item id -> name) instead of a raw JSON string the bot author has to parse.
 * Copy this class for each new operation; keep the fixed result envelope (status, http_status, count, error_message).
 */
@BotCommand
@CommandPkg(
        name = "getItems",
        label = "Items: Get all",
        description = "Calls GET {baseUrl}{path} and returns a dictionary of item id to item name, plus status, http_status and count.",
        node_label = "Get items from {{path}}",
        icon = "pkg.svg",
        comment = true,
        allowed_agent_targets = {AllowedTarget.WINDOWS, AllowedTarget.MAC_OS},
        return_type = DataType.DICTIONARY,
        return_sub_type = DataType.STRING,
        return_label = "Assign the result to",
        return_description = "Dictionary: status (success/error), http_status, count, error_message, and one entry per item (id -> name).",
        return_required = true)
public class GetItems {

    @Sessions
    private Map<String, Object> sessions;

    @Execute
    public DictionaryValue execute(
            @Idx(index = "1", type = AttributeType.TEXT)
            @Pkg(label = "Session name", description = "Session opened by the Connect action.",
                    default_value = "Default", default_value_type = DataType.STRING)
            @NotEmpty String sessionName,

            @Idx(index = "2", type = AttributeType.TEXT)
            @Pkg(label = "Path", description = "Path of the list endpoint, for example /v1/items. The response must be a JSON array of objects with id and name.",
                    default_value = "/v1/items", default_value_type = DataType.STRING)
            @NotEmpty String path) {
        Object o = sessions.get(sessionName);
        if (!(o instanceof Connection)) {
            throw new BotCommandException("No open session named '" + sessionName + "'. Add a Connect action earlier in the bot.");
        }
        Connection c = (Connection) o;
        Map<String, Value> out = new LinkedHashMap<>();
        try {
            HttpURLConnection h = (HttpURLConnection) new URL(c.baseUrl() + path).openConnection();
            h.setRequestProperty("Authorization", "Bearer " + c.token());
            h.setRequestProperty("Accept", "application/json");
            h.setConnectTimeout(c.timeoutSeconds() * 1000);
            h.setReadTimeout(c.timeoutSeconds() * 1000);
            int code = h.getResponseCode();
            InputStream in = code >= 400 ? h.getErrorStream() : h.getInputStream();
            String body = in == null ? "" : new String(in.readAllBytes(), StandardCharsets.UTF_8);
            out.put("http_status", new StringValue(String.valueOf(code)));
            if (code >= 400) {
                out.put("status", new StringValue("error"));
                out.put("error_message", new StringValue("HTTP " + code + ": " + (body.length() > 200 ? body.substring(0, 200) : body)));
                return new DictionaryValue(out);
            }
            JsonArray items = JsonParser.parseString(body).getAsJsonArray();
            out.put("status", new StringValue("success"));
            out.put("count", new StringValue(String.valueOf(items.size())));
            out.put("error_message", new StringValue(""));
            for (JsonElement e : items) {
                JsonObject item = e.getAsJsonObject();
                out.put(item.get("id").getAsString(), new StringValue(item.get("name").getAsString()));
            }
            return new DictionaryValue(out);
        } catch (BotCommandException e) {
            throw e;
        } catch (Exception e) {
            throw new BotCommandException("Get items failed: " + e.getMessage(), e);
        }
    }

    public void setSessions(Map<String, Object> sessions) { this.sessions = sessions; }
}
