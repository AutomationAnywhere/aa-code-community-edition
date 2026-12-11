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

/** Lists the participants of a conference. */
@BotCommand
@CommandPkg(
        name = "listConferenceParticipants",
        label = "Voice: List conference participants",
        description = "Lists the participants of a conference.",
        node_label = "List participants of {{conferenceSid}}",
        icon = "pkg.svg",
        comment = true,
        allowed_agent_targets = {AllowedTarget.WINDOWS, AllowedTarget.MAC_OS},
        return_type = DataType.DICTIONARY,
        return_sub_type = DataType.STRING,
        return_label = "Assign the result to",
        return_description = "Dictionary with items (JSON array of participants), count, truncated and the standard envelope keys.",
        return_required = true)
public class ListConferenceParticipants {

    private static final Logger logger = LogManager.getLogger(ListConferenceParticipants.class);

    @Sessions
    private Map<String, Object> sessions;

    @Execute
    public DictionaryValue execute(
            @Idx(index = "1", type = AttributeType.TEXT)
            @Pkg(label = "Session name", description = "Name of the Twilio session opened by the Connect action.", default_value = "Default", default_value_type = DataType.STRING)
            @NotEmpty
            String sessionName,

            @Idx(index = "2", type = AttributeType.TEXT)
            @Pkg(label = "Conference SID", description = "CF...")
            @NotEmpty
            String conferenceSid,

            @Idx(index = "3", type = AttributeType.NUMBER)
            @Pkg(label = "Maximum participants", description = "Max 1,000.", default_value = "50", default_value_type = DataType.NUMBER)
            Double limit) {
        return ActionRunner.run(sessions, sessionName, "List conference participants", c -> {
            String sid = Validate.sid("Conference SID", conferenceSid, "CF");
            TwilioResponse r = TwilioHttp.getAll(c, "api", c.apiPath("Conferences/" + sid + "/Participants.json"), new Params(), "participants", Validate.limit(limit, 50, 1000));
            return Result.of(r).list("participants");
        });
    }

    public void setSessions(Map<String, Object> sessions) {
        this.sessions = sessions;
    }
}
