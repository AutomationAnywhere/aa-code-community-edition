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

/** Triggers a Twilio Studio flow (REST API trigger) for a contact, with optional parameters available in the flow as flow.data. */
@BotCommand
@CommandPkg(
        name = "startStudioExecution",
        label = "Studio: Start flow execution",
        description = "Triggers a Twilio Studio flow (REST API trigger) for a contact, with optional parameters available in the flow as flow.data.",
        node_label = "Start Studio flow {{flowSid}} for {{to}}",
        icon = "pkg.svg",
        comment = true,
        allowed_agent_targets = {AllowedTarget.WINDOWS, AllowedTarget.MAC_OS},
        return_type = DataType.DICTIONARY,
        return_sub_type = DataType.STRING,
        return_label = "Assign the result to",
        return_description = "Dictionary with sid (FN...), twilio_status, flow_sid and the standard envelope keys.",
        return_required = true)
public class StartStudioExecution {

    private static final Logger logger = LogManager.getLogger(StartStudioExecution.class);

    @Sessions
    private Map<String, Object> sessions;

    @Execute
    public DictionaryValue execute(
            @Idx(index = "1", type = AttributeType.TEXT)
            @Pkg(label = "Session name", description = "Name of the Twilio session opened by the Connect action.", default_value = "Default", default_value_type = DataType.STRING)
            @NotEmpty
            String sessionName,

            @Idx(index = "2", type = AttributeType.TEXT)
            @Pkg(label = "Flow SID", description = "FW...")
            @NotEmpty
            String flowSid,

            @Idx(index = "3", type = AttributeType.TEXT)
            @Pkg(label = "To (contact)", description = "The contact's phone number or address.")
            @NotEmpty
            String to,

            @Idx(index = "4", type = AttributeType.TEXT)
            @Pkg(label = "From", description = "The Twilio number or channel address the flow acts as.")
            @NotEmpty
            String from,

            @Idx(index = "5", type = AttributeType.TEXTAREA)
            @Pkg(label = "Parameters (JSON)", description = "JSON object passed to the flow, e.g. {\"order_id\":\"123\"}.")
            String parametersJson) {
        return ActionRunner.run(sessions, sessionName, "Start flow execution", c -> {
            String sid = Validate.sid("Flow SID", flowSid, "FW");
            if (!Validate.blank(parametersJson)) {
                Json.parseOrFail("Parameters", parametersJson);
            }
            Params p = new Params().add("To", to).add("From", from).add("Parameters", parametersJson);
            TwilioResponse r = TwilioHttp.post(c, "studio", "/v2/Flows/" + sid + "/Executions", p);
            return Result.of(r).pick("sid", "status", "flow_sid", "contact_channel_address", "date_created", "url");
        });
    }

    public void setSessions(Map<String, Object> sessions) {
        this.sessions = sessions;
    }
}
