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

/** Creates a Twilio Verify service (the container for OTP verifications and its branding/settings). */
@BotCommand
@CommandPkg(
        name = "createVerifyService",
        label = "Verify: Create service",
        description = "Creates a Twilio Verify service (the container for OTP verifications and its branding/settings).",
        node_label = "Create Verify service {{friendlyName}}",
        icon = "pkg.svg",
        comment = true,
        allowed_agent_targets = {AllowedTarget.WINDOWS, AllowedTarget.MAC_OS},
        return_type = DataType.DICTIONARY,
        return_sub_type = DataType.STRING,
        return_label = "Assign the result to",
        return_description = "Dictionary with sid (VA...), friendly_name, code_length and the standard envelope keys.",
        return_required = true)
public class CreateVerifyService {

    private static final Logger logger = LogManager.getLogger(CreateVerifyService.class);

    @Sessions
    private Map<String, Object> sessions;

    @Execute
    public DictionaryValue execute(
            @Idx(index = "1", type = AttributeType.TEXT)
            @Pkg(label = "Session name", description = "Name of the Twilio session opened by the Connect action.", default_value = "Default", default_value_type = DataType.STRING)
            @NotEmpty
            String sessionName,

            @Idx(index = "2", type = AttributeType.TEXT)
            @Pkg(label = "Friendly name", description = "Shown in verification messages, e.g. your app name (max 30 characters).")
            @NotEmpty
            String friendlyName,

            @Idx(index = "3", type = AttributeType.NUMBER)
            @Pkg(label = "Code length", description = "Digits in the code (4-10).", default_value = "6", default_value_type = DataType.NUMBER)
            Double codeLength) {
        return ActionRunner.run(sessions, sessionName, "Create service", c -> {
            Params p = new Params().add("FriendlyName", friendlyName).add("CodeLength", codeLength);
            TwilioResponse r = TwilioHttp.post(c, "verify", "/v2/Services", p);
            return Result.of(r).pick("sid", "friendly_name", "code_length", "date_created");
        });
    }

    public void setSessions(Map<String, Object> sessions) {
        this.sessions = sessions;
    }
}
