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

/** Creates a Conversations API conversation, a persistent multi-channel thread (SMS, WhatsApp, chat). */
@BotCommand
@CommandPkg(
        name = "createConversation",
        label = "Conversations: Create conversation",
        description = "Creates a Conversations API conversation, a persistent multi-channel thread (SMS, WhatsApp, chat).",
        node_label = "Create conversation {{friendlyName}}",
        icon = "pkg.svg",
        comment = true,
        allowed_agent_targets = {AllowedTarget.WINDOWS, AllowedTarget.MAC_OS},
        return_type = DataType.DICTIONARY,
        return_sub_type = DataType.STRING,
        return_label = "Assign the result to",
        return_description = "Dictionary with sid (CH...), friendly_name, state and the standard envelope keys.",
        return_required = true)
public class CreateConversation {

    private static final Logger logger = LogManager.getLogger(CreateConversation.class);

    @Sessions
    private Map<String, Object> sessions;

    @Execute
    public DictionaryValue execute(
            @Idx(index = "1", type = AttributeType.TEXT)
            @Pkg(label = "Session name", description = "Name of the Twilio session opened by the Connect action.", default_value = "Default", default_value_type = DataType.STRING)
            @NotEmpty
            String sessionName,

            @Idx(index = "2", type = AttributeType.TEXT)
            @Pkg(label = "Friendly name")
            String friendlyName,

            @Idx(index = "3", type = AttributeType.TEXT)
            @Pkg(label = "Unique name", description = "Optional unique handle usable in place of the SID.")
            String uniqueName,

            @Idx(index = "4", type = AttributeType.TEXTAREA)
            @Pkg(label = "Attributes (JSON)", description = "Optional JSON object stored on the conversation.")
            String attributesJson) {
        return ActionRunner.run(sessions, sessionName, "Create conversation", c -> {
            if (!Validate.blank(attributesJson)) {
                Json.parseOrFail("Attributes", attributesJson);
            }
            Params p = new Params().add("FriendlyName", friendlyName).add("UniqueName", uniqueName).add("Attributes", attributesJson);
            TwilioResponse r = TwilioHttp.post(c, "conversations", "/v1/Conversations", p);
            return Result.of(r).pick("sid", "friendly_name", "unique_name", "state", "date_created");
        });
    }

    public void setSessions(Map<String, Object> sessions) {
        this.sessions = sessions;
    }
}
