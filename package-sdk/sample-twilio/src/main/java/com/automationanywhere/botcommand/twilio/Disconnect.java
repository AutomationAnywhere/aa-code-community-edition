package com.automationanywhere.botcommand.twilio;

import com.automationanywhere.botcommand.data.impl.StringValue;
import com.automationanywhere.botcommand.twilio.utils.TwilioConnection;
import com.automationanywhere.commandsdk.annotations.*;
import com.automationanywhere.commandsdk.annotations.rules.NotEmpty;
import com.automationanywhere.commandsdk.model.AllowedTarget;
import com.automationanywhere.commandsdk.model.AttributeType;
import com.automationanywhere.commandsdk.model.DataType;
import org.apache.logging.log4j.LogManager;
import org.apache.logging.log4j.Logger;

import java.util.Map;

/** Closes a Twilio session and drops its credentials from memory. Safe to call twice. */
@BotCommand
@CommandPkg(
        name = "disconnect",
        label = "Disconnect",
        description = "Closes a Twilio session and discards its credentials. Calling it for a session that is already closed does nothing.",
        node_label = "Disconnect Twilio session {{sessionName}}",
        icon = "pkg.svg",
        comment = true,
        allowed_agent_targets = {AllowedTarget.WINDOWS, AllowedTarget.MAC_OS},
        return_type = DataType.STRING,
        return_label = "Assign the message to",
        return_description = "A short message saying whether a session was closed.",
        return_required = false)
public class Disconnect {

    private static final Logger logger = LogManager.getLogger(Disconnect.class);

    @Sessions
    private Map<String, Object> sessions;

    @Execute
    public StringValue execute(
            @Idx(index = "1", type = AttributeType.TEXT)
            @Pkg(label = "Session name", description = "The session to close.",
                    default_value = "Default", default_value_type = DataType.STRING)
            @NotEmpty String sessionName) {
        Object o = sessions.remove(sessionName);
        if (o instanceof TwilioConnection) {
            ((TwilioConnection) o).close();
            logger.info("Disconnected Twilio session {}", sessionName);
            return new StringValue("Twilio session '" + sessionName + "' closed.");
        }
        logger.info("Disconnect: no open Twilio session named {}", sessionName);
        return new StringValue("No open Twilio session named '" + sessionName + "'.");
    }

    public void setSessions(Map<String, Object> sessions) {
        this.sessions = sessions;
    }
}
