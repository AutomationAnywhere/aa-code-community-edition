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

/** Permanently deletes a message record from the account. */
@BotCommand
@CommandPkg(
        name = "deleteMessage",
        label = "Messaging: Delete message",
        description = "Permanently deletes a message record from the account.",
        node_label = "Delete message {{messageSid}}",
        icon = "pkg.svg",
        comment = true,
        allowed_agent_targets = {AllowedTarget.WINDOWS, AllowedTarget.MAC_OS},
        return_type = DataType.DICTIONARY,
        return_sub_type = DataType.STRING,
        return_label = "Assign the result to",
        return_description = "Dictionary with deleted (true/false) and the standard envelope keys.",
        return_required = true)
public class DeleteMessage {

    private static final Logger logger = LogManager.getLogger(DeleteMessage.class);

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

            @Idx(index = "3", type = AttributeType.CHECKBOX)
            @Pkg(label = "Confirm permanent deletion", description = "Deletion cannot be undone. The action fails unless this is checked.", default_value = "false", default_value_type = DataType.BOOLEAN)
            Boolean confirm) {
        return ActionRunner.run(sessions, sessionName, "Delete message", c -> {
            String sid = Validate.sid("Message SID", messageSid, "SM", "MM");
            if (!Boolean.TRUE.equals(confirm)) {
                throw new IllegalArgumentException("Tick 'Confirm permanent deletion' to delete message " + sid + ".");
            }
            TwilioResponse r = TwilioHttp.delete(c, "api", c.apiPath("Messages/" + sid + ".json"));
            return Result.of(r).put("deleted", r.ok() ? "true" : "false");
        });
    }

    public void setSessions(Map<String, Object> sessions) {
        this.sessions = sessions;
    }
}
