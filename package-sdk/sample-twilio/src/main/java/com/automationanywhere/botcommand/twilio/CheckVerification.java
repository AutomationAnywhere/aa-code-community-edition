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

/** Checks the code a user entered. 'approved' is true only when the code is correct and still valid. */
@BotCommand
@CommandPkg(
        name = "checkVerification",
        label = "Verify: Check verification",
        description = "Checks the code a user entered. 'approved' is true only when the code is correct and still valid.",
        node_label = "Check verification code for {{to}}",
        icon = "pkg.svg",
        comment = true,
        allowed_agent_targets = {AllowedTarget.WINDOWS, AllowedTarget.MAC_OS},
        return_type = DataType.DICTIONARY,
        return_sub_type = DataType.STRING,
        return_label = "Assign the result to",
        return_description = "Dictionary with approved (true/false), twilio_status, valid and the standard envelope keys.",
        return_required = true)
public class CheckVerification {

    private static final Logger logger = LogManager.getLogger(CheckVerification.class);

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
            @Pkg(label = "Code", description = "The code the user entered.")
            @NotEmpty
            String code,

            @Idx(index = "4", type = AttributeType.TEXT)
            @Pkg(label = "To", description = "The phone number or email that was verified. Use this or the Verification SID.")
            String to,

            @Idx(index = "5", type = AttributeType.TEXT)
            @Pkg(label = "Verification SID", description = "VE... Use this or To.")
            String verificationSid) {
        return ActionRunner.run(sessions, sessionName, "Check verification", c -> {
            String sid = Validate.sid("Verify service SID", serviceSid, "VA");
            if (Validate.blank(to) == Validate.blank(verificationSid)) {
                throw new IllegalArgumentException("Provide exactly one of 'To' or 'Verification SID'.");
            }
            if (!Validate.blank(verificationSid)) {
                Validate.sid("Verification SID", verificationSid, "VE");
            }
            Params p = new Params().add("Code", code).add("To", to).add("VerificationSid", verificationSid);
            TwilioResponse r = TwilioHttp.post(c, "verify", "/v2/Services/" + sid + "/VerificationCheck", p);
            JsonObject o = r.object();
            boolean approved = o != null && "approved".equals(Json.str(o, "status")) && !"false".equals(Json.str(o, "valid"));
            return Result.of(r).put("approved", approved ? "true" : "false").pick("sid", "status", "valid", "to", "channel");
        });
    }

    public void setSessions(Map<String, Object> sessions) {
        this.sessions = sessions;
    }
}
