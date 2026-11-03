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

/** Lists call recordings on the account, or only those of one call. */
@BotCommand
@CommandPkg(
        name = "listRecordings",
        label = "Voice: List recordings",
        description = "Lists call recordings on the account, or only those of one call.",
        node_label = "List recordings (limit {{limit}})",
        icon = "pkg.svg",
        comment = true,
        allowed_agent_targets = {AllowedTarget.WINDOWS, AllowedTarget.MAC_OS},
        return_type = DataType.DICTIONARY,
        return_sub_type = DataType.STRING,
        return_label = "Assign the result to",
        return_description = "Dictionary with items (JSON array of recordings), count, truncated and the standard envelope keys.",
        return_required = true)
public class ListRecordings {

    private static final Logger logger = LogManager.getLogger(ListRecordings.class);

    @Sessions
    private Map<String, Object> sessions;

    @Execute
    public DictionaryValue execute(
            @Idx(index = "1", type = AttributeType.TEXT)
            @Pkg(label = "Session name", description = "Name of the Twilio session opened by the Connect action.", default_value = "Default", default_value_type = DataType.STRING)
            @NotEmpty
            String sessionName,

            @Idx(index = "2", type = AttributeType.TEXT)
            @Pkg(label = "Call SID", description = "CA... Only recordings of this call.")
            String callSid,

            @Idx(index = "3", type = AttributeType.TEXT)
            @Pkg(label = "Created on or after", description = "ISO 8601 date or datetime.")
            String createdAfter,

            @Idx(index = "4", type = AttributeType.TEXT)
            @Pkg(label = "Created on or before", description = "ISO 8601 date or datetime.")
            String createdBefore,

            @Idx(index = "5", type = AttributeType.NUMBER)
            @Pkg(label = "Maximum recordings", description = "Max 5,000.", default_value = "50", default_value_type = DataType.NUMBER)
            Double limit) {
        return ActionRunner.run(sessions, sessionName, "List recordings", c -> {
            String path = Validate.blank(callSid)
                    ? c.apiPath("Recordings.json")
                    : c.apiPath("Calls/" + Validate.sid("Call SID", callSid, "CA") + "/Recordings.json");
            Params p = new Params().add("DateCreated>", createdAfter).add("DateCreated<", createdBefore);
            TwilioResponse r = TwilioHttp.getAll(c, "api", path, p, "recordings", Validate.limit(limit, 50, 5000));
            return Result.of(r).list("recordings");
        });
    }

    public void setSessions(Map<String, Object> sessions) {
        this.sessions = sessions;
    }
}
