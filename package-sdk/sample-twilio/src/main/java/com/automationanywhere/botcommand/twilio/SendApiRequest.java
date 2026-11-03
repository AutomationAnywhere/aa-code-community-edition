package com.automationanywhere.botcommand.twilio;

import com.automationanywhere.botcommand.data.Value;
import com.automationanywhere.botcommand.data.impl.BooleanValue;
import com.automationanywhere.botcommand.data.impl.DictionaryValue;
import com.automationanywhere.botcommand.data.impl.StringValue;
import com.automationanywhere.botcommand.exception.BotCommandException;
import com.automationanywhere.botcommand.twilio.utils.*;
import com.automationanywhere.commandsdk.annotations.*;
import com.automationanywhere.commandsdk.annotations.rules.NotEmpty;
import com.automationanywhere.commandsdk.annotations.rules.CredentialAllowPassword;
import com.automationanywhere.commandsdk.model.AllowedTarget;
import com.automationanywhere.commandsdk.model.AttributeType;
import com.automationanywhere.commandsdk.model.DataType;
import com.automationanywhere.core.security.SecureString;
import com.google.gson.*;
import org.apache.logging.log4j.LogManager;
import org.apache.logging.log4j.Logger;

import java.net.URI;
import java.nio.file.*;
import java.util.*;

/** Calls any Twilio REST endpoint with the session's credentials. Use it for products without a dedicated action (Sync, TaskRouter, Video, Trunking...). */
@BotCommand
@CommandPkg(
        name = "sendApiRequest",
        label = "Twilio: Send API request",
        description = "Calls any Twilio REST endpoint with the session's credentials. Use it for products without a dedicated action (Sync, TaskRouter, Video, Trunking...).",
        node_label = "{{method}} {{product}} {{path}}",
        icon = "pkg.svg",
        comment = true,
        allowed_agent_targets = {AllowedTarget.WINDOWS, AllowedTarget.MAC_OS},
        return_type = DataType.DICTIONARY,
        return_sub_type = DataType.STRING,
        return_label = "Assign the result to",
        return_description = "Dictionary with the raw json response, http_status and the standard envelope keys.",
        return_required = true)
public class SendApiRequest {

    private static final Logger logger = LogManager.getLogger(SendApiRequest.class);

    @Sessions
    private Map<String, Object> sessions;

    @Execute
    public DictionaryValue execute(
            @Idx(index = "1", type = AttributeType.TEXT)
            @Pkg(label = "Session name", description = "Name of the Twilio session opened by the Connect action.", default_value = "Default", default_value_type = DataType.STRING)
            @NotEmpty
            String sessionName,

            @Idx(index = "2", type = AttributeType.SELECT, options = {
                    @Idx.Option(index = "2.1", pkg = @Pkg(label = "GET", value = "GET")),
                    @Idx.Option(index = "2.2", pkg = @Pkg(label = "POST", value = "POST")),
                    @Idx.Option(index = "2.3", pkg = @Pkg(label = "DELETE", value = "DELETE"))
            })
            @Pkg(label = "Method", default_value = "GET", default_value_type = DataType.STRING)
            @NotEmpty
            String method,

            @Idx(index = "3", type = AttributeType.TEXT)
            @Pkg(label = "Product", description = "Host prefix of the Twilio product: api, verify, lookups, studio, conversations, sync, taskrouter, ...", default_value = "api", default_value_type = DataType.STRING)
            @NotEmpty
            String product,

            @Idx(index = "4", type = AttributeType.TEXT)
            @Pkg(label = "Path", description = "Relative path, e.g. /2010-04-01/Accounts/{AccountSid}/Calls.json. {AccountSid} is replaced with the session's account.")
            @NotEmpty
            String path,

            @Idx(index = "5", type = AttributeType.DICTIONARY)
            @Pkg(label = "Parameters", description = "Query string for GET/DELETE; form fields for POST.")
            Map<String, Value> parameters,

            @Idx(index = "6", type = AttributeType.TEXTAREA)
            @Pkg(label = "JSON body", description = "POST only: send this JSON instead of form fields (for APIs that take JSON).")
            String jsonBody) {
        return ActionRunner.run(sessions, sessionName, "Send API request", c -> {
            String resolved = Validate.required("Path", path).replace("{AccountSid}", c.accountSid());
            if (resolved.contains("://") || resolved.contains("@") || resolved.contains("..")) {
                throw new IllegalArgumentException("Path must be a relative Twilio API path, but was '" + resolved + "'.");
            }
            Params p = new Params();
            if (parameters != null) {
                for (Map.Entry<String, Value> e : parameters.entrySet()) {
                    p.add(e.getKey(), e.getValue() == null || e.getValue().get() == null ? "" : String.valueOf(e.getValue().get()));
                }
            }
            TwilioResponse r;
            switch (method) {
                case "GET":
                    r = TwilioHttp.get(c, product, resolved, p);
                    break;
                case "DELETE":
                    r = TwilioHttp.execute(c, "DELETE", TwilioHttp.uri(c, product, resolved, p), null, null);
                    break;
                case "POST":
                    if (!Validate.blank(jsonBody)) {
                        Json.parseOrFail("JSON body", jsonBody);
                        r = TwilioHttp.execute(c, "POST", TwilioHttp.uri(c, product, resolved, null), jsonBody, "application/json");
                    } else {
                        r = TwilioHttp.post(c, product, resolved, p);
                    }
                    break;
                default:
                    throw new IllegalArgumentException("Unsupported method '" + method + "'.");
            }
            return Result.of(r);
        });
    }

    public void setSessions(Map<String, Object> sessions) {
        this.sessions = sessions;
    }
}
