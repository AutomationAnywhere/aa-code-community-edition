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

/** Fetches a Studio flow execution: status (active/ended) and its final context. */
@BotCommand
@CommandPkg(
        name = "getStudioExecution",
        label = "Studio: Get flow execution",
        description = "Fetches a Studio flow execution: status (active/ended) and its final context.",
        node_label = "Get Studio execution {{executionSid}}",
        icon = "pkg.svg",
        comment = true,
        allowed_agent_targets = {AllowedTarget.WINDOWS, AllowedTarget.MAC_OS},
        return_type = DataType.DICTIONARY,
        return_sub_type = DataType.STRING,
        return_label = "Assign the result to",
        return_description = "Dictionary with sid, twilio_status, context (JSON) and the standard envelope keys.",
        return_required = true)
public class GetStudioExecution {

    private static final Logger logger = LogManager.getLogger(GetStudioExecution.class);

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
            @Pkg(label = "Execution SID", description = "FN...")
            @NotEmpty
            String executionSid) {
        return ActionRunner.run(sessions, sessionName, "Get flow execution", c -> {
            String flow = Validate.sid("Flow SID", flowSid, "FW");
            String exec = Validate.sid("Execution SID", executionSid, "FN");
            TwilioResponse r = TwilioHttp.get(c, "studio", "/v2/Flows/" + flow + "/Executions/" + exec, null);
            return Result.of(r).pick("sid", "status", "flow_sid", "contact_channel_address", "context", "date_updated");
        });
    }

    public void setSessions(Map<String, Object> sessions) {
        this.sessions = sessions;
    }
}
