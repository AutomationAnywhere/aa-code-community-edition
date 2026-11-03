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

/** Lists the messages of a conversation. */
@BotCommand
@CommandPkg(
        name = "listConversationMessages",
        label = "Conversations: List messages",
        description = "Lists the messages of a conversation.",
        node_label = "List messages of {{conversationSid}}",
        icon = "pkg.svg",
        comment = true,
        allowed_agent_targets = {AllowedTarget.WINDOWS, AllowedTarget.MAC_OS},
        return_type = DataType.DICTIONARY,
        return_sub_type = DataType.STRING,
        return_label = "Assign the result to",
        return_description = "Dictionary with items (JSON array of messages), count, truncated and the standard envelope keys.",
        return_required = true)
public class ListConversationMessages {

    private static final Logger logger = LogManager.getLogger(ListConversationMessages.class);

    @Sessions
    private Map<String, Object> sessions;

    @Execute
    public DictionaryValue execute(
            @Idx(index = "1", type = AttributeType.TEXT)
            @Pkg(label = "Session name", description = "Name of the Twilio session opened by the Connect action.", default_value = "Default", default_value_type = DataType.STRING)
            @NotEmpty
            String sessionName,

            @Idx(index = "2", type = AttributeType.TEXT)
            @Pkg(label = "Conversation SID", description = "CH...")
            @NotEmpty
            String conversationSid,

            @Idx(index = "3", type = AttributeType.SELECT, options = {
                    @Idx.Option(index = "3.1", pkg = @Pkg(label = "Oldest first", value = "asc")),
                    @Idx.Option(index = "3.2", pkg = @Pkg(label = "Newest first", value = "desc"))
            })
            @Pkg(label = "Order", default_value = "asc", default_value_type = DataType.STRING)
            String order,

            @Idx(index = "4", type = AttributeType.NUMBER)
            @Pkg(label = "Maximum messages", description = "Max 5,000.", default_value = "50", default_value_type = DataType.NUMBER)
            Double limit) {
        return ActionRunner.run(sessions, sessionName, "List messages", c -> {
            String sid = Validate.sid("Conversation SID", conversationSid, "CH");
            Params p = new Params().add("Order", order);
            TwilioResponse r = TwilioHttp.getAll(c, "conversations", "/v1/Conversations/" + sid + "/Messages", p, "messages", Validate.limit(limit, 50, 5000));
            return Result.of(r).list("messages");
        });
    }

    public void setSessions(Map<String, Object> sessions) {
        this.sessions = sessions;
    }
}
