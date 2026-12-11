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

/** Fetches the account: name, status (active/suspended) and type (Trial/Full). */
@BotCommand
@CommandPkg(
        name = "getAccount",
        label = "Account: Get account",
        description = "Fetches the account: name, status (active/suspended) and type (Trial/Full).",
        node_label = "Get Twilio account",
        icon = "pkg.svg",
        comment = true,
        allowed_agent_targets = {AllowedTarget.WINDOWS, AllowedTarget.MAC_OS},
        return_type = DataType.DICTIONARY,
        return_sub_type = DataType.STRING,
        return_label = "Assign the result to",
        return_description = "Dictionary with sid, friendly_name, twilio_status, type and the standard envelope keys.",
        return_required = true)
public class GetAccount {

    private static final Logger logger = LogManager.getLogger(GetAccount.class);

    @Sessions
    private Map<String, Object> sessions;

    @Execute
    public DictionaryValue execute(
            @Idx(index = "1", type = AttributeType.TEXT)
            @Pkg(label = "Session name", description = "Name of the Twilio session opened by the Connect action.", default_value = "Default", default_value_type = DataType.STRING)
            @NotEmpty
            String sessionName) {
        return ActionRunner.run(sessions, sessionName, "Get account", c -> {
            TwilioResponse r = TwilioHttp.get(c, "api", "/2010-04-01/Accounts/" + c.accountSid() + ".json", null);
            return Result.of(r).pick("sid", "friendly_name", "status", "type", "date_created");
        });
    }

    public void setSessions(Map<String, Object> sessions) {
        this.sessions = sessions;
    }
}
