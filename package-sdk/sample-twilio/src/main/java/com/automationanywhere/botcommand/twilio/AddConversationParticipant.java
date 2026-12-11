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

/** Adds an SMS/WhatsApp participant (by phone address) or a chat participant (by identity) to a conversation. */
@BotCommand
@CommandPkg(
        name = "addConversationParticipant",
        label = "Conversations: Add participant",
        description = "Adds an SMS/WhatsApp participant (by phone address) or a chat participant (by identity) to a conversation.",
        node_label = "Add participant to {{conversationSid}}",
        icon = "pkg.svg",
        comment = true,
        allowed_agent_targets = {AllowedTarget.WINDOWS, AllowedTarget.MAC_OS},
        return_type = DataType.DICTIONARY,
        return_sub_type = DataType.STRING,
        return_label = "Assign the result to",
        return_description = "Dictionary with sid (MB...), conversation_sid, identity and the standard envelope keys.",
        return_required = true)
public class AddConversationParticipant {

    private static final Logger logger = LogManager.getLogger(AddConversationParticipant.class);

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
                    @Idx.Option(index = "3.1", pkg = @Pkg(label = "SMS / WhatsApp (phone address)", value = "sms")),
                    @Idx.Option(index = "3.2", pkg = @Pkg(label = "Chat (identity)", value = "chat"))
            })
            @Pkg(label = "Participant type", default_value = "sms", default_value_type = DataType.STRING)
            @NotEmpty
            String kind,

            @Idx(index = "4", type = AttributeType.TEXT)
            @Pkg(label = "Participant address", description = "For SMS/WhatsApp: the participant's number, e.g. +15551234567 or whatsapp:+15551234567.")
            String address,

            @Idx(index = "5", type = AttributeType.TEXT)
            @Pkg(label = "Twilio address", description = "For SMS/WhatsApp: your Twilio number or whatsapp: sender the participant talks to.")
            String proxyAddress,

            @Idx(index = "6", type = AttributeType.TEXT)
            @Pkg(label = "Identity", description = "For chat participants: the user identity.")
            String identity) {
        return ActionRunner.run(sessions, sessionName, "Add participant", c -> {
            String sid = Validate.sid("Conversation SID", conversationSid, "CH");
            Params p = new Params();
            if ("chat".equals(kind)) {
                p.add("Identity", Validate.required("Identity", identity));
            } else {
                p.add("MessagingBinding.Address", Validate.required("Participant address", address))
                        .add("MessagingBinding.ProxyAddress", Validate.required("Twilio address", proxyAddress));
            }
            TwilioResponse r = TwilioHttp.post(c, "conversations", "/v1/Conversations/" + sid + "/Participants", p);
            return Result.of(r).pick("sid", "conversation_sid", "identity", "messaging_binding", "date_created");
        });
    }

    public void setSessions(Map<String, Object> sessions) {
        this.sessions = sessions;
    }
}
