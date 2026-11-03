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

/** Places an outbound call that runs TwiML from a URL or inline TwiML (for example a ConversationRelay session). */
@BotCommand
@CommandPkg(
        name = "makeCall",
        label = "Voice: Make call",
        description = "Places an outbound call that runs TwiML from a URL or inline TwiML (for example a ConversationRelay session).",
        node_label = "Call {{to}}",
        icon = "pkg.svg",
        comment = true,
        allowed_agent_targets = {AllowedTarget.WINDOWS, AllowedTarget.MAC_OS},
        return_type = DataType.DICTIONARY,
        return_sub_type = DataType.STRING,
        return_label = "Assign the result to",
        return_description = "Dictionary with sid, twilio_status, to, from and the standard envelope keys.",
        return_required = true)
public class MakeCall {

    private static final Logger logger = LogManager.getLogger(MakeCall.class);

    @Sessions
    private Map<String, Object> sessions;

    @Execute
    public DictionaryValue execute(
            @Idx(index = "1", type = AttributeType.TEXT)
            @Pkg(label = "Session name", description = "Name of the Twilio session opened by the Connect action.", default_value = "Default", default_value_type = DataType.STRING)
            @NotEmpty
            String sessionName,

            @Idx(index = "2", type = AttributeType.TEXT)
            @Pkg(label = "To", description = "Destination in E.164 (+15551234567), sip: URI or client: identity.")
            @NotEmpty
            String to,

            @Idx(index = "3", type = AttributeType.TEXT)
            @Pkg(label = "From", description = "A Twilio or verified caller ID number in E.164.")
            @NotEmpty
            String from,

            @Idx(index = "4", type = AttributeType.TEXT)
            @Pkg(label = "TwiML URL", description = "URL Twilio fetches for instructions. Use this or Inline TwiML.")
            String url,

            @Idx(index = "5", type = AttributeType.TEXTAREA)
            @Pkg(label = "Inline TwiML", description = "TwiML to run directly, e.g. from 'Build ConversationRelay TwiML'. No webhook needed.")
            String twiml,

            @Idx(index = "6", type = AttributeType.TEXT)
            @Pkg(label = "Status callback URL", description = "Receives call progress events.")
            String statusCallback,

            @Idx(index = "7", type = AttributeType.TEXT)
            @Pkg(label = "Status callback events", description = "Space-separated: initiated ringing answered completed.")
            String statusCallbackEvents,

            @Idx(index = "8", type = AttributeType.CHECKBOX)
            @Pkg(label = "Record the call", description = "Records the call. Check your local recording-consent rules first.", default_value = "false", default_value_type = DataType.BOOLEAN)
            Boolean record,

            @Idx(index = "9", type = AttributeType.SELECT, options = {
                    @Idx.Option(index = "9.1", pkg = @Pkg(label = "Mono", value = "mono")),
                    @Idx.Option(index = "9.2", pkg = @Pkg(label = "Dual (caller and callee separate)", value = "dual"))
            })
            @Pkg(label = "Recording channels", default_value = "mono", default_value_type = DataType.STRING)
            String recordingChannels,

            @Idx(index = "10", type = AttributeType.SELECT, options = {
                    @Idx.Option(index = "10.1", pkg = @Pkg(label = "Off", value = "None")),
                    @Idx.Option(index = "10.2", pkg = @Pkg(label = "Enable", value = "Enable")),
                    @Idx.Option(index = "10.3", pkg = @Pkg(label = "Detect message end", value = "DetectMessageEnd"))
            })
            @Pkg(label = "Answering machine detection", default_value = "None", default_value_type = DataType.STRING)
            String machineDetection,

            @Idx(index = "11", type = AttributeType.NUMBER)
            @Pkg(label = "Ring timeout (seconds)", description = "How long to let it ring (5-600).", default_value = "60", default_value_type = DataType.NUMBER)
            Double timeout,

            @Idx(index = "12", type = AttributeType.NUMBER)
            @Pkg(label = "Maximum call length (seconds)", description = "Optional hard limit on the call duration.")
            Double timeLimit,

            @Idx(index = "13", type = AttributeType.TEXT)
            @Pkg(label = "Send digits", description = "DTMF digits to send on answer, e.g. ww1234#.")
            String sendDigits) {
        return ActionRunner.run(sessions, sessionName, "Make call", c -> {
            Validate.required("To", to);
            Validate.required("From", from);
            boolean hasUrl = !Validate.blank(url);
            boolean hasTwiml = !Validate.blank(twiml);
            if (hasUrl == hasTwiml) {
                throw new IllegalArgumentException("Provide exactly one of 'TwiML URL' or 'Inline TwiML'.");
            }
            Params p = new Params().add("To", to).add("From", from).add("Url", url).addRaw("Twiml", twiml)
                    .add("StatusCallback", statusCallback).add("SendDigits", sendDigits)
                    .add("Timeout", timeout).add("TimeLimit", timeLimit);
            if (!Validate.blank(statusCallbackEvents)) {
                for (String ev : statusCallbackEvents.trim().split("[\\s,]+")) {
                    p.add("StatusCallbackEvent", ev);
                }
            }
            if (Boolean.TRUE.equals(record)) {
                p.add("Record", true).add("RecordingChannels", recordingChannels);
            }
            if (!Validate.blank(machineDetection) && !"None".equals(machineDetection)) {
                p.add("MachineDetection", machineDetection);
            }
            TwilioResponse r = TwilioHttp.post(c, "api", c.apiPath("Calls.json"), p);
            return Result.of(r).pick("sid", "status", "to", "from", "direction", "duration", "start_time", "end_time", "price", "price_unit", "answered_by", "parent_call_sid", "date_created");
        });
    }

    public void setSessions(Map<String, Object> sessions) {
        this.sessions = sessions;
    }
}
