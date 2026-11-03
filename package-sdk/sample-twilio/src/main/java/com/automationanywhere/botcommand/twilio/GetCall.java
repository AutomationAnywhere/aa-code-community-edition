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

/** Fetches a call by SID: status, duration, price and who answered. */
@BotCommand
@CommandPkg(
        name = "getCall",
        label = "Voice: Get call",
        description = "Fetches a call by SID: status, duration, price and who answered.",
        node_label = "Get call {{callSid}}",
        icon = "pkg.svg",
        comment = true,
        allowed_agent_targets = {AllowedTarget.WINDOWS, AllowedTarget.MAC_OS},
        return_type = DataType.DICTIONARY,
        return_sub_type = DataType.STRING,
        return_label = "Assign the result to",
        return_description = "Dictionary with sid, twilio_status, duration, answered_by and the standard envelope keys.",
        return_required = true)
public class GetCall {

    private static final Logger logger = LogManager.getLogger(GetCall.class);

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
            String callSid) {
        return ActionRunner.run(sessions, sessionName, "Get call", c -> {
            String sid = Validate.sid("Call SID", callSid, "CA");
            TwilioResponse r = TwilioHttp.get(c, "api", c.apiPath("Calls/" + sid + ".json"), null);
            return Result.of(r).pick("sid", "status", "to", "from", "direction", "duration", "start_time", "end_time", "price", "price_unit", "answered_by", "parent_call_sid", "date_created");
        });
    }

    public void setSessions(Map<String, Object> sessions) {
        this.sessions = sessions;
    }
}
