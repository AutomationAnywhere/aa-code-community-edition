package com.automationanywhere.botcommand.__pkg__;

import com.automationanywhere.botcommand.data.impl.StringValue;
import com.automationanywhere.botcommand.exception.BotCommandException;
import com.automationanywhere.botcommand.__pkg__.utils.Connection;
import com.automationanywhere.commandsdk.annotations.*;
import com.automationanywhere.commandsdk.annotations.rules.CredentialAllowPassword;
import com.automationanywhere.commandsdk.annotations.rules.NotEmpty;
import com.automationanywhere.commandsdk.model.AllowedTarget;
import com.automationanywhere.commandsdk.model.AttributeType;
import com.automationanywhere.commandsdk.model.DataType;
import com.automationanywhere.core.security.SecureString;

import java.util.Map;

/** Opens a session that every other __PKG__ action in the bot reuses by name. */
@BotCommand
@CommandPkg(
        name = "connect",
        label = "Connect",
        description = "Opens a __PKG__ session. Other __PKG__ actions use it by session name. Use the Credential Vault for the secret.",
        node_label = "Connect to {{baseUrl}} as session {{sessionName}}",
        icon = "pkg.svg",
        comment = true,
        // WINDOWS and MAC_OS only. Any HEADLESS / *_CLOUD target makes Control Room reject the JAR ("invalid signature").
        allowed_agent_targets = {AllowedTarget.WINDOWS, AllowedTarget.MAC_OS},
        return_type = DataType.STRING,
        return_label = "Assign the message to",
        return_description = "A short message confirming the session is open.",
        return_required = false)
public class Connect {

    @Sessions
    private Map<String, Object> sessions;

    @Execute
    public StringValue execute(
            @Idx(index = "1", type = AttributeType.TEXT)
            @Pkg(label = "Session name", description = "Name later actions use to find this session.",
                    default_value = "Default", default_value_type = DataType.STRING)
            @NotEmpty String sessionName,

            @Idx(index = "2", type = AttributeType.TEXT)
            @Pkg(label = "Base URL", description = "Root URL of the service, for example https://api.example.com")
            @NotEmpty String baseUrl,

            @Idx(index = "3", type = AttributeType.CREDENTIAL)
            @Pkg(label = "API token", description = "Pick a Credential Vault attribute (recommended).")
            @NotEmpty @CredentialAllowPassword SecureString token,

            @Idx(index = "4", type = AttributeType.NUMBER)
            @Pkg(label = "Timeout (seconds)", description = "Per-request timeout (1-300).",
                    default_value = "30", default_value_type = DataType.NUMBER)
            Double timeoutSeconds) {
        if (!baseUrl.startsWith("http://") && !baseUrl.startsWith("https://")) {
            throw new BotCommandException("Connect failed: Base URL must start with http:// or https://");
        }
        int timeout = timeoutSeconds == null ? 30 : (int) Math.max(1, Math.min(timeoutSeconds, 300));
        Object previous = sessions.put(sessionName, new Connection(baseUrl, token.getInsecureString(), timeout));
        if (previous instanceof Connection) {
            ((Connection) previous).close();
        }
        return new StringValue("__PKG__ session '" + sessionName + "' is open.");
    }

    public void setSessions(Map<String, Object> sessions) { this.sessions = sessions; }
}
