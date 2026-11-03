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

/** Starts a Conversational Intelligence transcription of a Twilio recording or an external audio URL. */
@BotCommand
@CommandPkg(
        name = "createTranscript",
        label = "Intelligence: Create transcript",
        description = "Starts a Conversational Intelligence transcription of a Twilio recording or an external audio URL.",
        node_label = "Create transcript from {{recordingSid}}",
        icon = "pkg.svg",
        comment = true,
        allowed_agent_targets = {AllowedTarget.WINDOWS, AllowedTarget.MAC_OS},
        return_type = DataType.DICTIONARY,
        return_sub_type = DataType.STRING,
        return_label = "Assign the result to",
        return_description = "Dictionary with sid (GT...), twilio_status (queued), service_sid and the standard envelope keys.",
        return_required = true)
public class CreateTranscript {

    private static final Logger logger = LogManager.getLogger(CreateTranscript.class);

    @Sessions
    private Map<String, Object> sessions;

    @Execute
    public DictionaryValue execute(
            @Idx(index = "1", type = AttributeType.TEXT)
            @Pkg(label = "Session name", description = "Name of the Twilio session opened by the Connect action.", default_value = "Default", default_value_type = DataType.STRING)
            @NotEmpty
            String sessionName,

            @Idx(index = "2", type = AttributeType.TEXT)
            @Pkg(label = "Intelligence service SID", description = "GA... The Conversational Intelligence service whose language operators run on the transcript.")
            @NotEmpty
            String serviceSid,

            @Idx(index = "3", type = AttributeType.TEXT)
            @Pkg(label = "Recording SID", description = "RE... Use this or Media URL.")
            String recordingSid,

            @Idx(index = "4", type = AttributeType.TEXT)
            @Pkg(label = "Media URL", description = "Publicly reachable audio URL. Use this or Recording SID.")
            String mediaUrl,

            @Idx(index = "5", type = AttributeType.TEXT)
            @Pkg(label = "Customer key", description = "Your own reference (max 64 characters), echoed back on the transcript.")
            String customerKey) {
        return ActionRunner.run(sessions, sessionName, "Create transcript", c -> {
            String svc = Validate.sid("Intelligence service SID", serviceSid, "GA");
            if (Validate.blank(recordingSid) == Validate.blank(mediaUrl)) {
                throw new IllegalArgumentException("Provide exactly one of 'Recording SID' or 'Media URL'.");
            }
            JsonObject media = new JsonObject();
            if (!Validate.blank(recordingSid)) {
                media.addProperty("source_sid", Validate.sid("Recording SID", recordingSid, "RE"));
            } else {
                media.addProperty("media_url", mediaUrl.trim());
            }
            JsonObject channel = new JsonObject();
            channel.add("media_properties", media);
            Params p = new Params().add("ServiceSid", svc).add("Channel", channel.toString()).add("CustomerKey", customerKey);
            TwilioResponse r = TwilioHttp.post(c, "intelligence", "/v2/Transcripts", p);
            return Result.of(r).pick("sid", "status", "service_sid", "customer_key", "date_created");
        });
    }

    public void setSessions(Map<String, Object> sessions) {
        this.sessions = sessions;
    }
}
