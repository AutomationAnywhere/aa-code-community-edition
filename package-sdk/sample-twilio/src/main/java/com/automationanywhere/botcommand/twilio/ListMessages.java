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

/** Lists messages on the account, optionally filtered by sender, recipient or date sent. */
@BotCommand
@CommandPkg(
        name = "listMessages",
        label = "Messaging: List messages",
        description = "Lists messages on the account, optionally filtered by sender, recipient or date sent.",
        node_label = "List messages (limit {{limit}})",
        icon = "pkg.svg",
        comment = true,
        allowed_agent_targets = {AllowedTarget.WINDOWS, AllowedTarget.MAC_OS},
        return_type = DataType.DICTIONARY,
        return_sub_type = DataType.STRING,
        return_label = "Assign the result to",
        return_description = "Dictionary with items (JSON array of messages), count, truncated and the standard envelope keys.",
        return_required = true)
public class ListMessages {

    private static final Logger logger = LogManager.getLogger(ListMessages.class);

    @Sessions
    private Map<String, Object> sessions;

    @Execute
    public DictionaryValue execute(
            @Idx(index = "1", type = AttributeType.TEXT)
            @Pkg(label = "Session name", description = "Name of the Twilio session opened by the Connect action.", default_value = "Default", default_value_type = DataType.STRING)
            @NotEmpty
            String sessionName,

            @Idx(index = "2", type = AttributeType.TEXT)
            @Pkg(label = "To", description = "Only messages sent to this number.")
            String to,

            @Idx(index = "3", type = AttributeType.TEXT)
            @Pkg(label = "From", description = "Only messages sent from this number.")
            String from,

            @Idx(index = "4", type = AttributeType.TEXT)
            @Pkg(label = "Sent on or after", description = "ISO 8601 date or datetime, e.g. 2026-10-01.")
            String sentAfter,

            @Idx(index = "5", type = AttributeType.TEXT)
            @Pkg(label = "Sent on or before", description = "ISO 8601 date or datetime.")
            String sentBefore,

            @Idx(index = "6", type = AttributeType.NUMBER)
            @Pkg(label = "Maximum messages", description = "Pages are fetched until this many are collected (max 5,000).", default_value = "50", default_value_type = DataType.NUMBER)
            Double limit) {
        return ActionRunner.run(sessions, sessionName, "List messages", c -> {
            Params p = new Params().add("To", to).add("From", from).add("DateSent>", sentAfter).add("DateSent<", sentBefore);
            TwilioResponse r = TwilioHttp.getAll(c, "api", c.apiPath("Messages.json"), p, "messages", Validate.limit(limit, 50, 5000));
            return Result.of(r).list("messages");
        });
    }

    public void setSessions(Map<String, Object> sessions) {
        this.sessions = sessions;
    }
}
