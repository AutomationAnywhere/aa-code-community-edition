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

/** Posts a message into a conversation; Twilio delivers it on each participant's channel. */
@BotCommand
@CommandPkg(
        name = "sendConversationMessage",
        label = "Conversations: Send message",
        description = "Posts a message into a conversation; Twilio delivers it on each participant's channel.",
        node_label = "Send conversation message to {{conversationSid}}",
        icon = "pkg.svg",
        comment = true,
        allowed_agent_targets = {AllowedTarget.WINDOWS, AllowedTarget.MAC_OS},
        return_type = DataType.DICTIONARY,
        return_sub_type = DataType.STRING,
        return_label = "Assign the result to",
        return_description = "Dictionary with sid (IM...), index, author, body and the standard envelope keys.",
        return_required = true)
public class SendConversationMessage {

    private static final Logger logger = LogManager.getLogger(SendConversationMessage.class);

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

            @Idx(index = "3", type = AttributeType.TEXT)
            @Pkg(label = "Author", description = "Identity shown as the sender.", default_value = "system", default_value_type = DataType.STRING)
            String author,

            @Idx(index = "4", type = AttributeType.TEXTAREA)
            @Pkg(label = "Body")
            @NotEmpty
            String body,

            @Idx(index = "5", type = AttributeType.TEXT)
            @Pkg(label = "Media SID", description = "ME... Optional media from the Media API.")
            String mediaSid) {
        return ActionRunner.run(sessions, sessionName, "Send message", c -> {
            String sid = Validate.sid("Conversation SID", conversationSid, "CH");
            Params p = new Params().add("Author", author).addRaw("Body", body).add("MediaSid", mediaSid);
            TwilioResponse r = TwilioHttp.post(c, "conversations", "/v1/Conversations/" + sid + "/Messages", p);
            return Result.of(r).pick("sid", "index", "author", "body", "date_created");
        });
    }

    public void setSessions(Map<String, Object> sessions) {
        this.sessions = sessions;
    }
}
