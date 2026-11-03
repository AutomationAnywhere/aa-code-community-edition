package com.automationanywhere.botcommand.__pkg__;

import com.automationanywhere.botcommand.data.impl.StringValue;
import com.automationanywhere.botcommand.__pkg__.utils.Connection;
import com.automationanywhere.commandsdk.annotations.*;
import com.automationanywhere.commandsdk.annotations.rules.NotEmpty;
import com.automationanywhere.commandsdk.model.AllowedTarget;
import com.automationanywhere.commandsdk.model.AttributeType;
import com.automationanywhere.commandsdk.model.DataType;

import java.util.Map;

/** Closes a session and drops its credentials. Safe to call twice. */
@BotCommand
@CommandPkg(
        name = "disconnect",
        label = "Disconnect",
        description = "Closes a __PKG__ session and discards its credentials. Does nothing if it is already closed.",
        node_label = "Disconnect session {{sessionName}}",
        icon = "pkg.svg",
        comment = true,
        allowed_agent_targets = {AllowedTarget.WINDOWS, AllowedTarget.MAC_OS},
        return_type = DataType.STRING,
        return_label = "Assign the message to",
        return_description = "A short message saying whether a session was closed.",
        return_required = false)
public class Disconnect {

    @Sessions
    private Map<String, Object> sessions;

    @Execute
    public StringValue execute(
            @Idx(index = "1", type = AttributeType.TEXT)
            @Pkg(label = "Session name", description = "The session to close.",
                    default_value = "Default", default_value_type = DataType.STRING)
            @NotEmpty String sessionName) {
        Object o = sessions.remove(sessionName);
        if (o instanceof Connection) {
            ((Connection) o).close();
            return new StringValue("Session '" + sessionName + "' closed.");
        }
        return new StringValue("No open session named '" + sessionName + "'.");
    }

    public void setSessions(Map<String, Object> sessions) { this.sessions = sessions; }
}
