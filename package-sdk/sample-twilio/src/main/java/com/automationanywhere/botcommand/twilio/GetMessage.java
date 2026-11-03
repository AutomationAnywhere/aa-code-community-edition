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

/** Fetches a message by SID, including its delivery status and any error code. */
@BotCommand
@CommandPkg(
        name = "getMessage",
        label = "Messaging: Get message",
        description = "Fetches a message by SID, including its delivery status and any error code.",
        node_label = "Get message {{messageSid}}",
        icon = "pkg.svg",
        comment = true,
        allowed_agent_targets = {AllowedTarget.WINDOWS, AllowedTarget.MAC_OS},
        return_type = DataType.DICTIONARY,
        return_sub_type = DataType.STRING,
        return_label = "Assign the result to",
        return_description = "Dictionary with sid, twilio_status, to, from, body, twilio_error_code and the standard envelope keys.",
        return_required = true)
public class GetMessage {

    private static final Logger logger = LogManager.getLogger(GetMessage.class);

    @Sessions
    private Map<String, Object> sessions;

    @Execute
    public DictionaryValue execute(
            @Idx(index = "1", type = AttributeType.TEXT)
            @Pkg(label = "Session name", description = "Name of the Twilio session opened by the Connect action.", default_value = "Default", default_value_type = DataType.STRING)
            @NotEmpty
            String sessionName,

            @Idx(index = "2", type = AttributeType.TEXT)
            @Pkg(label = "Message SID", description = "SM... or MM...")
            @NotEmpty
            String messageSid) {
        return ActionRunner.run(sessions, sessionName, "Get message", c -> {
            String sid = Validate.sid("Message SID", messageSid, "SM", "MM");
            TwilioResponse r = TwilioHttp.get(c, "api", c.apiPath("Messages/" + sid + ".json"), null);
            return Result.of(r).pick("sid", "status", "to", "from", "body", "num_segments", "num_media", "price", "price_unit", "direction", "error_code", "error_message", "date_created", "date_sent");
        });
    }

    public void setSessions(Map<String, Object> sessions) {
        this.sessions = sessions;
    }
}
