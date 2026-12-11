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

/** Controls a live call: hang up, cancel while ringing, redirect to a TwiML URL, or replace its TwiML. */
@BotCommand
@CommandPkg(
        name = "updateCall",
        label = "Voice: Update call",
        description = "Controls a live call: hang up, cancel while ringing, redirect to a TwiML URL, or replace its TwiML.",
        node_label = "{{operation}} call {{callSid}}",
        icon = "pkg.svg",
        comment = true,
        allowed_agent_targets = {AllowedTarget.WINDOWS, AllowedTarget.MAC_OS},
        return_type = DataType.DICTIONARY,
        return_sub_type = DataType.STRING,
        return_label = "Assign the result to",
        return_description = "Dictionary with sid, twilio_status and the standard envelope keys.",
        return_required = true)
public class UpdateCall {

    private static final Logger logger = LogManager.getLogger(UpdateCall.class);

    @Sessions
    private Map<String, Object> sessions;

    @Execute
    public DictionaryValue execute(
            @Idx(index = "1", type = AttributeType.TEXT)
            @Pkg(label = "Session name", description = "Name of the Twilio session opened by the Connect action.", default_value = "Default", default_value_type = DataType.STRING)
            @NotEmpty
            String sessionName,

            @Idx(index = "2", type = AttributeType.TEXT)
            @Pkg(label = "Call SID", description = "CA...")
            @NotEmpty
            String callSid,

            @Idx(index = "3", type = AttributeType.SELECT, options = {
                    @Idx.Option(index = "3.1", pkg = @Pkg(label = "End the call", value = "end")),
                    @Idx.Option(index = "3.2", pkg = @Pkg(label = "Cancel while ringing", value = "cancel")),
                    @Idx.Option(index = "3.3", pkg = @Pkg(label = "Redirect to TwiML URL", value = "redirect")),
                    @Idx.Option(index = "3.4", pkg = @Pkg(label = "Replace with inline TwiML", value = "twiml"))
            })
            @Pkg(label = "Operation", default_value = "end", default_value_type = DataType.STRING)
            @NotEmpty
            String operation,

            @Idx(index = "4", type = AttributeType.TEXTAREA)
            @Pkg(label = "URL or TwiML", description = "Required for Redirect (a URL) and Replace (TwiML).")
            String value) {
        return ActionRunner.run(sessions, sessionName, "Update call", c -> {
            String sid = Validate.sid("Call SID", callSid, "CA");
            Params p = new Params();
            switch (operation) {
                case "end": p.add("Status", "completed"); break;
                case "cancel": p.add("Status", "canceled"); break;
                case "redirect": p.add("Url", Validate.required("URL or TwiML", value)); break;
                case "twiml": p.addRaw("Twiml", Validate.required("URL or TwiML", value)); break;
                default: throw new IllegalArgumentException("Unknown operation '" + operation + "'.");
            }
            TwilioResponse r = TwilioHttp.post(c, "api", c.apiPath("Calls/" + sid + ".json"), p);
            return Result.of(r).pick("sid", "status", "end_time", "duration");
        });
    }

    public void setSessions(Map<String, Object> sessions) {
        this.sessions = sessions;
    }
}
