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

/** Releases (deletes) a phone number from the account. The number may not be recoverable. */
@BotCommand
@CommandPkg(
        name = "releasePhoneNumber",
        label = "Numbers: Release phone number",
        description = "Releases (deletes) a phone number from the account. The number may not be recoverable.",
        node_label = "Release phone number {{numberSid}}",
        icon = "pkg.svg",
        comment = true,
        allowed_agent_targets = {AllowedTarget.WINDOWS, AllowedTarget.MAC_OS},
        return_type = DataType.DICTIONARY,
        return_sub_type = DataType.STRING,
        return_label = "Assign the result to",
        return_description = "Dictionary with released (true/false) and the standard envelope keys.",
        return_required = true)
public class ReleasePhoneNumber {

    private static final Logger logger = LogManager.getLogger(ReleasePhoneNumber.class);

    @Sessions
    private Map<String, Object> sessions;

    @Execute
    public DictionaryValue execute(
            @Idx(index = "1", type = AttributeType.TEXT)
            @Pkg(label = "Session name", description = "Name of the Twilio session opened by the Connect action.", default_value = "Default", default_value_type = DataType.STRING)
            @NotEmpty
            String sessionName,

            @Idx(index = "2", type = AttributeType.TEXT)
            @Pkg(label = "Phone number SID", description = "PN...")
            @NotEmpty
            String numberSid,

            @Idx(index = "3", type = AttributeType.CHECKBOX)
            @Pkg(label = "Confirm release", description = "Releasing a number cannot be undone. The action fails unless this is checked.", default_value = "false", default_value_type = DataType.BOOLEAN)
            Boolean confirm) {
        return ActionRunner.run(sessions, sessionName, "Release phone number", c -> {
            String sid = Validate.sid("Phone number SID", numberSid, "PN");
            if (!Boolean.TRUE.equals(confirm)) {
                throw new IllegalArgumentException("Tick 'Confirm release' to release " + sid + ".");
            }
            TwilioResponse r = TwilioHttp.delete(c, "api", c.apiPath("IncomingPhoneNumbers/" + sid + ".json"));
            return Result.of(r).put("released", r.ok() ? "true" : "false");
        });
    }

    public void setSessions(Map<String, Object> sessions) {
        this.sessions = sessions;
    }
}
