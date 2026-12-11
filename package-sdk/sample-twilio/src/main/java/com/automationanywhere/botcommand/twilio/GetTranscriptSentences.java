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

/** Returns a completed transcript sentence by sentence, plus a plain 'channel: text' version ready to summarize. */
@BotCommand
@CommandPkg(
        name = "getTranscriptSentences",
        label = "Intelligence: Get transcript sentences",
        description = "Returns a completed transcript sentence by sentence, plus a plain 'channel: text' version ready to summarize.",
        node_label = "Get sentences of {{transcriptSid}}",
        icon = "pkg.svg",
        comment = true,
        allowed_agent_targets = {AllowedTarget.WINDOWS, AllowedTarget.MAC_OS},
        return_type = DataType.DICTIONARY,
        return_sub_type = DataType.STRING,
        return_label = "Assign the result to",
        return_description = "Dictionary with text (one line per sentence), items (JSON array), count and the standard envelope keys.",
        return_required = true)
public class GetTranscriptSentences {

    private static final Logger logger = LogManager.getLogger(GetTranscriptSentences.class);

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
            String transcriptSid,

            @Idx(index = "3", type = AttributeType.NUMBER)
            @Pkg(label = "Maximum sentences", description = "Max 5,000.", default_value = "1000", default_value_type = DataType.NUMBER)
            Double limit) {
        return ActionRunner.run(sessions, sessionName, "Get transcript sentences", c -> {
            String sid = Validate.sid("Transcript SID", transcriptSid, "GT");
            TwilioResponse r = TwilioHttp.getAll(c, "intelligence", "/v2/Transcripts/" + sid + "/Sentences", new Params(), "sentences", Validate.limit(limit, 1000, 5000));
            Result result = Result.of(r).list("sentences");
            StringBuilder text = new StringBuilder();
            JsonObject o = r.object();
            if (o != null && o.has("sentences") && o.get("sentences").isJsonArray()) {
                for (JsonElement el : o.getAsJsonArray("sentences")) {
                    JsonObject s = el.getAsJsonObject();
                    if (text.length() > 0) {
                        text.append('\n');
                    }
                    text.append("[channel ").append(Json.str(s, "media_channel")).append("] ").append(Json.str(s, "transcript"));
                }
            }
            return result.put("text", text.toString());
        });
    }

    public void setSessions(Map<String, Object> sessions) {
        this.sessions = sessions;
    }
}
