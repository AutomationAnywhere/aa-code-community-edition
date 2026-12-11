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

/** Sends a one-time passcode by SMS, voice call, email or WhatsApp. */
@BotCommand
@CommandPkg(
        name = "startVerification",
        label = "Verify: Start verification",
        description = "Sends a one-time passcode by SMS, voice call, email or WhatsApp.",
        node_label = "Send {{channel}} verification to {{to}}",
        icon = "pkg.svg",
        comment = true,
        allowed_agent_targets = {AllowedTarget.WINDOWS, AllowedTarget.MAC_OS},
        return_type = DataType.DICTIONARY,
        return_sub_type = DataType.STRING,
        return_label = "Assign the result to",
        return_description = "Dictionary with sid (VE...), twilio_status (pending), to, channel and the standard envelope keys.",
        return_required = true)
public class StartVerification {

    private static final Logger logger = LogManager.getLogger(StartVerification.class);

    @Sessions
    private Map<String, Object> sessions;

    @Execute
    public DictionaryValue execute(
            @Idx(index = "1", type = AttributeType.TEXT)
            @Pkg(label = "Session name", description = "Name of the Twilio session opened by the Connect action.", default_value = "Default", default_value_type = DataType.STRING)
            @NotEmpty
            String sessionName,

            @Idx(index = "2", type = AttributeType.TEXT)
            @Pkg(label = "Verify service SID", description = "VA...")
            @NotEmpty
            String serviceSid,

            @Idx(index = "3", type = AttributeType.TEXT)
            @Pkg(label = "To", description = "Phone number in E.164, or an email address for the email channel.")
            @NotEmpty
            String to,

            @Idx(index = "4", type = AttributeType.SELECT, options = {
                    @Idx.Option(index = "4.1", pkg = @Pkg(label = "SMS", value = "sms")),
                    @Idx.Option(index = "4.2", pkg = @Pkg(label = "Voice call", value = "call")),
                    @Idx.Option(index = "4.3", pkg = @Pkg(label = "Email", value = "email")),
                    @Idx.Option(index = "4.4", pkg = @Pkg(label = "WhatsApp", value = "whatsapp"))
            })
            @Pkg(label = "Channel", default_value = "sms", default_value_type = DataType.STRING)
            @NotEmpty
            String channel,

            @Idx(index = "5", type = AttributeType.TEXT)
            @Pkg(label = "Locale", description = "Optional language for the message, e.g. en, es, fr.")
            String locale) {
        return ActionRunner.run(sessions, sessionName, "Start verification", c -> {
            String sid = Validate.sid("Verify service SID", serviceSid, "VA");
            Params p = new Params().add("To", to).add("Channel", channel).add("Locale", locale);
            TwilioResponse r = TwilioHttp.post(c, "verify", "/v2/Services/" + sid + "/Verifications", p);
            return Result.of(r).pick("sid", "status", "to", "channel", "valid", "date_created");
        });
    }

    public void setSessions(Map<String, Object> sessions) {
        this.sessions = sessions;
    }
}
