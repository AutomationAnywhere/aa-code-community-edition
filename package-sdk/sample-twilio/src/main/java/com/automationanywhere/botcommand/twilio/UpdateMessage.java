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

/** Redacts the body of a sent message, or cancels a scheduled message. */
@BotCommand
@CommandPkg(
        name = "updateMessage",
        label = "Messaging: Update message",
        description = "Redacts the body of a sent message, or cancels a scheduled message.",
        node_label = "{{operation}} message {{messageSid}}",
        icon = "pkg.svg",
        comment = true,
        allowed_agent_targets = {AllowedTarget.WINDOWS, AllowedTarget.MAC_OS},
        return_type = DataType.DICTIONARY,
        return_sub_type = DataType.STRING,
        return_label = "Assign the result to",
        return_description = "Dictionary with sid, twilio_status, body and the standard envelope keys.",
        return_required = true)
public class UpdateMessage {

    private static final Logger logger = LogManager.getLogger(UpdateMessage.class);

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
            String messageSid,

            @Idx(index = "3", type = AttributeType.SELECT, options = {
                    @Idx.Option(index = "3.1", pkg = @Pkg(label = "Redact message body", value = "redact")),
                    @Idx.Option(index = "3.2", pkg = @Pkg(label = "Cancel scheduled message", value = "cancel"))
            })
            @Pkg(label = "Operation", default_value = "redact", default_value_type = DataType.STRING)
            @NotEmpty
            String operation) {
        return ActionRunner.run(sessions, sessionName, "Update message", c -> {
            String sid = Validate.sid("Message SID", messageSid, "SM", "MM");
            Params p = new Params();
            if ("cancel".equals(operation)) {
                p.add("Status", "canceled");
            } else {
                p.addAlways("Body", "");
            }
            TwilioResponse r = TwilioHttp.post(c, "api", c.apiPath("Messages/" + sid + ".json"), p);
            return Result.of(r).pick("sid", "status", "body", "date_updated");
        });
    }

    public void setSessions(Map<String, Object> sessions) {
        this.sessions = sessions;
    }
}
