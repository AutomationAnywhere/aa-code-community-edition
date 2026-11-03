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

/** Fetches a recording's metadata and the URL of its audio. */
@BotCommand
@CommandPkg(
        name = "getRecording",
        label = "Voice: Get recording",
        description = "Fetches a recording's metadata and the URL of its audio.",
        node_label = "Get recording {{recordingSid}}",
        icon = "pkg.svg",
        comment = true,
        allowed_agent_targets = {AllowedTarget.WINDOWS, AllowedTarget.MAC_OS},
        return_type = DataType.DICTIONARY,
        return_sub_type = DataType.STRING,
        return_label = "Assign the result to",
        return_description = "Dictionary with sid, call_sid, duration, media_url_mp3 and the standard envelope keys.",
        return_required = true)
public class GetRecording {

    private static final Logger logger = LogManager.getLogger(GetRecording.class);

    @Sessions
    private Map<String, Object> sessions;

    @Execute
    public DictionaryValue execute(
            @Idx(index = "1", type = AttributeType.TEXT)
            @Pkg(label = "Session name", description = "Name of the Twilio session opened by the Connect action.", default_value = "Default", default_value_type = DataType.STRING)
            @NotEmpty
            String sessionName,

            @Idx(index = "2", type = AttributeType.TEXT)
            @Pkg(label = "Recording SID", description = "RE...")
            @NotEmpty
            String recordingSid) {
        return ActionRunner.run(sessions, sessionName, "Get recording", c -> {
            String sid = Validate.sid("Recording SID", recordingSid, "RE");
            TwilioResponse r = TwilioHttp.get(c, "api", c.apiPath("Recordings/" + sid + ".json"), null);
            return Result.of(r).pick("sid", "call_sid", "status", "duration", "channels", "source", "price", "price_unit", "date_created", "uri").put("media_url_mp3", c.baseUrl("api") + c.apiPath("Recordings/" + sid + ".mp3"));
        });
    }

    public void setSessions(Map<String, Object> sessions) {
        this.sessions = sessions;
    }
}
