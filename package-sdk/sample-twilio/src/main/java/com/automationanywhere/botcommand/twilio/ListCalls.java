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

/** Lists calls on the account, optionally filtered by status, parties or start time. */
@BotCommand
@CommandPkg(
        name = "listCalls",
        label = "Voice: List calls",
        description = "Lists calls on the account, optionally filtered by status, parties or start time.",
        node_label = "List calls (limit {{limit}})",
        icon = "pkg.svg",
        comment = true,
        allowed_agent_targets = {AllowedTarget.WINDOWS, AllowedTarget.MAC_OS},
        return_type = DataType.DICTIONARY,
        return_sub_type = DataType.STRING,
        return_label = "Assign the result to",
        return_description = "Dictionary with items (JSON array of calls), count, truncated and the standard envelope keys.",
        return_required = true)
public class ListCalls {

    private static final Logger logger = LogManager.getLogger(ListCalls.class);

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
                    @Idx.Option(index = "2.2", pkg = @Pkg(label = "Queued", value = "queued")),
                    @Idx.Option(index = "2.3", pkg = @Pkg(label = "Ringing", value = "ringing")),
                    @Idx.Option(index = "2.4", pkg = @Pkg(label = "In progress", value = "in-progress")),
                    @Idx.Option(index = "2.5", pkg = @Pkg(label = "Completed", value = "completed")),
                    @Idx.Option(index = "2.6", pkg = @Pkg(label = "Busy", value = "busy")),
                    @Idx.Option(index = "2.7", pkg = @Pkg(label = "Failed", value = "failed")),
                    @Idx.Option(index = "2.8", pkg = @Pkg(label = "No answer", value = "no-answer")),
                    @Idx.Option(index = "2.9", pkg = @Pkg(label = "Canceled", value = "canceled"))
            })
            @Pkg(label = "Status", default_value = "any", default_value_type = DataType.STRING)
            String callStatus,

            @Idx(index = "3", type = AttributeType.TEXT)
            @Pkg(label = "To", description = "Only calls to this number.")
            String to,

            @Idx(index = "4", type = AttributeType.TEXT)
            @Pkg(label = "From", description = "Only calls from this number.")
            String from,

            @Idx(index = "5", type = AttributeType.TEXT)
            @Pkg(label = "Started on or after", description = "ISO 8601 date or datetime.")
            String startedAfter,

            @Idx(index = "6", type = AttributeType.TEXT)
            @Pkg(label = "Started on or before", description = "ISO 8601 date or datetime.")
            String startedBefore,

            @Idx(index = "7", type = AttributeType.NUMBER)
            @Pkg(label = "Maximum calls", description = "Pages are fetched until this many are collected (max 5,000).", default_value = "50", default_value_type = DataType.NUMBER)
            Double limit) {
        return ActionRunner.run(sessions, sessionName, "List calls", c -> {
            Params p = new Params().add("To", to).add("From", from).add("StartTime>", startedAfter).add("StartTime<", startedBefore);
            if (!Validate.blank(callStatus) && !"any".equals(callStatus)) {
                p.add("Status", callStatus);
            }
            TwilioResponse r = TwilioHttp.getAll(c, "api", c.apiPath("Calls.json"), p, "calls", Validate.limit(limit, 50, 5000));
            return Result.of(r).list("calls");
        });
    }

    public void setSessions(Map<String, Object> sessions) {
        this.sessions = sessions;
    }
}
