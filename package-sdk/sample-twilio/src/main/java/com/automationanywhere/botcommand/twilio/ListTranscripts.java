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

/** Lists Conversational Intelligence transcripts, optionally by service, status or source recording. */
@BotCommand
@CommandPkg(
        name = "listTranscripts",
        label = "Intelligence: List transcripts",
        description = "Lists Conversational Intelligence transcripts, optionally by service, status or source recording.",
        node_label = "List transcripts (limit {{limit}})",
        icon = "pkg.svg",
        comment = true,
        allowed_agent_targets = {AllowedTarget.WINDOWS, AllowedTarget.MAC_OS},
        return_type = DataType.DICTIONARY,
        return_sub_type = DataType.STRING,
        return_label = "Assign the result to",
        return_description = "Dictionary with items (JSON array of transcripts), count, truncated and the standard envelope keys.",
        return_required = true)
public class ListTranscripts {

    private static final Logger logger = LogManager.getLogger(ListTranscripts.class);

    @Sessions
    private Map<String, Object> sessions;

    @Execute
    public DictionaryValue execute(
            @Idx(index = "1", type = AttributeType.TEXT)
            @Pkg(label = "Session name", description = "Name of the Twilio session opened by the Connect action.", default_value = "Default", default_value_type = DataType.STRING)
            @NotEmpty
            String sessionName,

            @Idx(index = "2", type = AttributeType.TEXT)
            @Pkg(label = "Intelligence service SID", description = "GA... Only transcripts of this service.")
            String serviceSid,

            @Idx(index = "3", type = AttributeType.SELECT, options = {
                    @Idx.Option(index = "3.1", pkg = @Pkg(label = "Any", value = "any")),
                    @Idx.Option(index = "3.2", pkg = @Pkg(label = "Queued", value = "queued")),
                    @Idx.Option(index = "3.3", pkg = @Pkg(label = "In progress", value = "in-progress")),
                    @Idx.Option(index = "3.4", pkg = @Pkg(label = "Completed", value = "completed")),
                    @Idx.Option(index = "3.5", pkg = @Pkg(label = "Failed", value = "failed")),
                    @Idx.Option(index = "3.6", pkg = @Pkg(label = "Canceled", value = "canceled"))
            })
            @Pkg(label = "Status", default_value = "any", default_value_type = DataType.STRING)
            String transcriptStatus,

            @Idx(index = "4", type = AttributeType.TEXT)
            @Pkg(label = "Recording SID", description = "RE... Only transcripts of this recording.")
            String recordingSid,

            @Idx(index = "5", type = AttributeType.NUMBER)
            @Pkg(label = "Maximum transcripts", description = "Max 5,000.", default_value = "50", default_value_type = DataType.NUMBER)
            Double limit) {
        return ActionRunner.run(sessions, sessionName, "List transcripts", c -> {
            Params p = new Params();
            if (!Validate.blank(serviceSid)) { p.add("ServiceSid", Validate.sid("Intelligence service SID", serviceSid, "GA")); }
            if (!Validate.blank(recordingSid)) { p.add("SourceSid", Validate.sid("Recording SID", recordingSid, "RE")); }
            if (!Validate.blank(transcriptStatus) && !"any".equals(transcriptStatus)) { p.add("Status", transcriptStatus); }
            TwilioResponse r = TwilioHttp.getAll(c, "intelligence", "/v2/Transcripts", p, "transcripts", Validate.limit(limit, 50, 5000));
            return Result.of(r).list("transcripts");
        });
    }

    public void setSessions(Map<String, Object> sessions) {
        this.sessions = sessions;
    }
}
