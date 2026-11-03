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

/** Lists conferences, optionally filtered by status, name or creation date. */
@BotCommand
@CommandPkg(
        name = "listConferences",
        label = "Voice: List conferences",
        description = "Lists conferences, optionally filtered by status, name or creation date.",
        node_label = "List conferences (limit {{limit}})",
        icon = "pkg.svg",
        comment = true,
        allowed_agent_targets = {AllowedTarget.WINDOWS, AllowedTarget.MAC_OS},
        return_type = DataType.DICTIONARY,
        return_sub_type = DataType.STRING,
        return_label = "Assign the result to",
        return_description = "Dictionary with items (JSON array of conferences), count, truncated and the standard envelope keys.",
        return_required = true)
public class ListConferences {

    private static final Logger logger = LogManager.getLogger(ListConferences.class);

    @Sessions
    private Map<String, Object> sessions;

    @Execute
    public DictionaryValue execute(
            @Idx(index = "1", type = AttributeType.TEXT)
            @Pkg(label = "Session name", description = "Name of the Twilio session opened by the Connect action.", default_value = "Default", default_value_type = DataType.STRING)
            @NotEmpty
            String sessionName,

            @Idx(index = "2", type = AttributeType.SELECT, options = {
                    @Idx.Option(index = "2.1", pkg = @Pkg(label = "Any", value = "any")),
                    @Idx.Option(index = "2.2", pkg = @Pkg(label = "Initializing", value = "init")),
                    @Idx.Option(index = "2.3", pkg = @Pkg(label = "In progress", value = "in-progress")),
                    @Idx.Option(index = "2.4", pkg = @Pkg(label = "Completed", value = "completed"))
            })
            @Pkg(label = "Status", default_value = "any", default_value_type = DataType.STRING)
            String conferenceStatus,

            @Idx(index = "3", type = AttributeType.TEXT)
            @Pkg(label = "Friendly name", description = "Exact conference name.")
            String friendlyName,

            @Idx(index = "4", type = AttributeType.TEXT)
            @Pkg(label = "Created on or after", description = "ISO 8601 date.")
            String createdAfter,

            @Idx(index = "5", type = AttributeType.NUMBER)
            @Pkg(label = "Maximum conferences", description = "Max 5,000.", default_value = "50", default_value_type = DataType.NUMBER)
            Double limit) {
        return ActionRunner.run(sessions, sessionName, "List conferences", c -> {
            Params p = new Params().add("FriendlyName", friendlyName).add("DateCreated>", createdAfter);
            if (!Validate.blank(conferenceStatus) && !"any".equals(conferenceStatus)) {
                p.add("Status", conferenceStatus);
            }
            TwilioResponse r = TwilioHttp.getAll(c, "api", c.apiPath("Conferences.json"), p, "conferences", Validate.limit(limit, 50, 5000));
            return Result.of(r).list("conferences");
        });
    }

    public void setSessions(Map<String, Object> sessions) {
        this.sessions = sessions;
    }
}
