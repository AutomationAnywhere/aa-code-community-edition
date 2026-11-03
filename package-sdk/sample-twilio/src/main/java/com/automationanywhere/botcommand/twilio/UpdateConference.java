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

/** Ends a live conference or plays an announcement into it. */
@BotCommand
@CommandPkg(
        name = "updateConference",
        label = "Voice: Update conference",
        description = "Ends a live conference or plays an announcement into it.",
        node_label = "{{operation}} conference {{conferenceSid}}",
        icon = "pkg.svg",
        comment = true,
        allowed_agent_targets = {AllowedTarget.WINDOWS, AllowedTarget.MAC_OS},
        return_type = DataType.DICTIONARY,
        return_sub_type = DataType.STRING,
        return_label = "Assign the result to",
        return_description = "Dictionary with sid, twilio_status and the standard envelope keys.",
        return_required = true)
public class UpdateConference {

    private static final Logger logger = LogManager.getLogger(UpdateConference.class);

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

            @Idx(index = "3", type = AttributeType.SELECT, options = {
                    @Idx.Option(index = "3.1", pkg = @Pkg(label = "End the conference", value = "end")),
                    @Idx.Option(index = "3.2", pkg = @Pkg(label = "Play an announcement", value = "announce"))
            })
            @Pkg(label = "Operation", default_value = "end", default_value_type = DataType.STRING)
            @NotEmpty
            String operation,

            @Idx(index = "4", type = AttributeType.TEXT)
            @Pkg(label = "Announcement URL", description = "TwiML URL, required for Announce.")
            String announceUrl) {
        return ActionRunner.run(sessions, sessionName, "Update conference", c -> {
            String sid = Validate.sid("Conference SID", conferenceSid, "CF");
            Params p = new Params();
            if ("announce".equals(operation)) {
                p.add("AnnounceUrl", Validate.required("Announcement URL", announceUrl));
            } else {
                p.add("Status", "completed");
            }
            TwilioResponse r = TwilioHttp.post(c, "api", c.apiPath("Conferences/" + sid + ".json"), p);
            return Result.of(r).pick("sid", "status", "friendly_name");
        });
    }

    public void setSessions(Map<String, Object> sessions) {
        this.sessions = sessions;
    }
}
