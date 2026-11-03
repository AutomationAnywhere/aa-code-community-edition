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

/** Sends an SMS, MMS or WhatsApp message (or a Content template) from a Twilio number or Messaging Service. */
@BotCommand
@CommandPkg(
        name = "sendMessage",
        label = "Messaging: Send message",
        description = "Sends an SMS, MMS or WhatsApp message (or a Content template) from a Twilio number or Messaging Service.",
        node_label = "Send message to {{to}}",
        icon = "pkg.svg",
        comment = true,
        allowed_agent_targets = {AllowedTarget.WINDOWS, AllowedTarget.MAC_OS},
        return_type = DataType.DICTIONARY,
        return_sub_type = DataType.STRING,
        return_label = "Assign the result to",
        return_description = "Dictionary with sid, twilio_status, to, from, body, num_segments, price and the standard envelope keys.",
        return_required = true)
public class SendMessage {

    private static final Logger logger = LogManager.getLogger(SendMessage.class);

    @Sessions
    private Map<String, Object> sessions;

    @Execute
    public DictionaryValue execute(
            @Idx(index = "1", type = AttributeType.TEXT)
            @Pkg(label = "Session name", description = "Name of the Twilio session opened by the Connect action.", default_value = "Default", default_value_type = DataType.STRING)
            @NotEmpty
            String sessionName,

            @Idx(index = "2", type = AttributeType.TEXT)
            @Pkg(label = "To", description = "Destination in E.164 (+15551234567) or whatsapp:+15551234567.")
            @NotEmpty
            String to,

            @Idx(index = "3", type = AttributeType.TEXT)
            @Pkg(label = "From", description = "A Twilio number, alphanumeric sender ID or whatsapp: sender. Leave blank when using a Messaging Service SID.")
            String from,

            @Idx(index = "4", type = AttributeType.TEXT)
            @Pkg(label = "Messaging Service SID", description = "MG... Use instead of From to send through a Messaging Service (required for scheduling).")
            String messagingServiceSid,

            @Idx(index = "5", type = AttributeType.TEXTAREA)
            @Pkg(label = "Body", description = "Message text (up to 1,600 characters).")
            String body,

            @Idx(index = "6", type = AttributeType.TEXTAREA)
            @Pkg(label = "Media URLs", description = "One public URL per line to send as MMS/WhatsApp media.")
            String mediaUrls,

            @Idx(index = "7", type = AttributeType.TEXT)
            @Pkg(label = "Content template SID", description = "HX... Send an approved Content template instead of a free-form body.")
            String contentSid,

            @Idx(index = "8", type = AttributeType.TEXT)
            @Pkg(label = "Content variables (JSON)", description = "JSON object of template variables, e.g. {\"1\":\"Micah\"}.")
            String contentVariables,

            @Idx(index = "9", type = AttributeType.TEXT)
            @Pkg(label = "Status callback URL", description = "Twilio posts delivery status changes here.")
            String statusCallback,

            @Idx(index = "10", type = AttributeType.TEXT)
            @Pkg(label = "Schedule send time (UTC)", description = "ISO 8601, e.g. 2026-10-12T15:00:00Z. Requires a Messaging Service SID. Must be 15 minutes to 35 days ahead.")
            String scheduleAt) {
        return ActionRunner.run(sessions, sessionName, "Send message", c -> {
            Validate.required("To", to);
            if (Validate.blank(from) && Validate.blank(messagingServiceSid)) {
                throw new IllegalArgumentException("Provide either 'From' or a 'Messaging Service SID'.");
            }
            if (Validate.blank(body) && Validate.blank(mediaUrls) && Validate.blank(contentSid)) {
                throw new IllegalArgumentException("Provide at least one of Body, Media URLs or Content template SID.");
            }
            if (!Validate.blank(messagingServiceSid)) {
                Validate.sid("Messaging Service SID", messagingServiceSid, "MG");
            }
            if (!Validate.blank(contentSid)) {
                Validate.sid("Content template SID", contentSid, "HX");
            }
            if (!Validate.blank(contentVariables)) {
                Json.parseOrFail("Content variables", contentVariables);
            }
            Params p = new Params().add("To", to).add("From", from).add("MessagingServiceSid", messagingServiceSid)
                    .addRaw("Body", body).addLines("MediaUrl", mediaUrls).add("ContentSid", contentSid)
                    .add("ContentVariables", contentVariables).add("StatusCallback", statusCallback);
            if (!Validate.blank(scheduleAt)) {
                if (Validate.blank(messagingServiceSid)) {
                    throw new IllegalArgumentException("Scheduling a message requires a Messaging Service SID.");
                }
                p.add("ScheduleType", "fixed").add("SendAt", scheduleAt);
            }
            TwilioResponse r = TwilioHttp.post(c, "api", c.apiPath("Messages.json"), p);
            return Result.of(r).pick("sid", "status", "to", "from", "body", "num_segments", "num_media", "price", "price_unit", "direction", "error_code", "error_message", "date_created", "date_sent");
        });
    }

    public void setSessions(Map<String, Object> sessions) {
        this.sessions = sessions;
    }
}
