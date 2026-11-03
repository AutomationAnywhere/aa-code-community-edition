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

/** Fetches a transcript's status (queued, in-progress, completed, failed) and metadata. */
@BotCommand
@CommandPkg(
        name = "getTranscript",
        label = "Intelligence: Get transcript",
        description = "Fetches a transcript's status (queued, in-progress, completed, failed) and metadata.",
        node_label = "Get transcript {{transcriptSid}}",
        icon = "pkg.svg",
        comment = true,
        allowed_agent_targets = {AllowedTarget.WINDOWS, AllowedTarget.MAC_OS},
        return_type = DataType.DICTIONARY,
        return_sub_type = DataType.STRING,
        return_label = "Assign the result to",
        return_description = "Dictionary with sid, twilio_status, language_code, duration and the standard envelope keys.",
        return_required = true)
public class GetTranscript {

    private static final Logger logger = LogManager.getLogger(GetTranscript.class);

    @Sessions
    private Map<String, Object> sessions;

    @Execute
    public DictionaryValue execute(
            @Idx(index = "1", type = AttributeType.TEXT)
            @Pkg(label = "Session name", description = "Name of the Twilio session opened by the Connect action.", default_value = "Default", default_value_type = DataType.STRING)
            @NotEmpty
            String sessionName,

            @Idx(index = "2", type = AttributeType.TEXT)
            @Pkg(label = "Transcript SID", description = "GT...")
            @NotEmpty
            String transcriptSid) {
        return ActionRunner.run(sessions, sessionName, "Get transcript", c -> {
            String sid = Validate.sid("Transcript SID", transcriptSid, "GT");
            TwilioResponse r = TwilioHttp.get(c, "intelligence", "/v2/Transcripts/" + sid, null);
            return Result.of(r).pick("sid", "status", "service_sid", "language_code", "duration", "media_start_time", "date_created", "date_updated");
        });
    }

    public void setSessions(Map<String, Object> sessions) {
        this.sessions = sessions;
    }
}
