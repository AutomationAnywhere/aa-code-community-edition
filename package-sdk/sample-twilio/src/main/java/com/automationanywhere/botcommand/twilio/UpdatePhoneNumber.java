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

/** Changes a number's friendly name and voice/SMS webhooks, e.g. to point it at a ConversationRelay endpoint. */
@BotCommand
@CommandPkg(
        name = "updatePhoneNumber",
        label = "Numbers: Update phone number",
        description = "Changes a number's friendly name and voice/SMS webhooks, e.g. to point it at a ConversationRelay endpoint.",
        node_label = "Update phone number {{numberSid}}",
        icon = "pkg.svg",
        comment = true,
        allowed_agent_targets = {AllowedTarget.WINDOWS, AllowedTarget.MAC_OS},
        return_type = DataType.DICTIONARY,
        return_sub_type = DataType.STRING,
        return_label = "Assign the result to",
        return_description = "Dictionary with sid, phone_number, voice_url, sms_url and the standard envelope keys.",
        return_required = true)
public class UpdatePhoneNumber {

    private static final Logger logger = LogManager.getLogger(UpdatePhoneNumber.class);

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

            @Idx(index = "3", type = AttributeType.TEXT)
            @Pkg(label = "Friendly name")
            String friendlyName,

            @Idx(index = "4", type = AttributeType.TEXT)
            @Pkg(label = "Voice webhook URL", description = "Twilio POSTs here when the number receives a call.")
            String voiceUrl,

            @Idx(index = "5", type = AttributeType.TEXT)
            @Pkg(label = "SMS webhook URL", description = "Twilio POSTs here when the number receives a message.")
            String smsUrl,

            @Idx(index = "6", type = AttributeType.TEXT)
            @Pkg(label = "Status callback URL")
            String statusCallback) {
        return ActionRunner.run(sessions, sessionName, "Update phone number", c -> {
            String sid = Validate.sid("Phone number SID", numberSid, "PN");
            if (Validate.blank(friendlyName) && Validate.blank(voiceUrl) && Validate.blank(smsUrl) && Validate.blank(statusCallback)) {
                throw new IllegalArgumentException("Provide at least one property to change.");
            }
            Params p = new Params().add("FriendlyName", friendlyName).add("VoiceUrl", voiceUrl).add("SmsUrl", smsUrl)
                    .add("StatusCallback", statusCallback);
            if (!Validate.blank(voiceUrl)) { p.add("VoiceMethod", "POST"); }
            if (!Validate.blank(smsUrl)) { p.add("SmsMethod", "POST"); }
            TwilioResponse r = TwilioHttp.post(c, "api", c.apiPath("IncomingPhoneNumbers/" + sid + ".json"), p);
            return Result.of(r).pick("sid", "phone_number", "friendly_name", "capabilities", "voice_url", "sms_url", "status_callback", "date_created");
        });
    }

    public void setSessions(Map<String, Object> sessions) {
        this.sessions = sessions;
    }
}
