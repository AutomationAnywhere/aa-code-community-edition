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

/** Lists the phone numbers owned by the account with their webhook configuration. */
@BotCommand
@CommandPkg(
        name = "listIncomingNumbers",
        label = "Numbers: List your numbers",
        description = "Lists the phone numbers owned by the account with their webhook configuration.",
        node_label = "List phone numbers (limit {{limit}})",
        icon = "pkg.svg",
        comment = true,
        allowed_agent_targets = {AllowedTarget.WINDOWS, AllowedTarget.MAC_OS},
        return_type = DataType.DICTIONARY,
        return_sub_type = DataType.STRING,
        return_label = "Assign the result to",
        return_description = "Dictionary with items (JSON array of numbers), count, truncated and the standard envelope keys.",
        return_required = true)
public class ListIncomingNumbers {

    private static final Logger logger = LogManager.getLogger(ListIncomingNumbers.class);

    @Sessions
    private Map<String, Object> sessions;

    @Execute
    public DictionaryValue execute(
            @Idx(index = "1", type = AttributeType.TEXT)
            @Pkg(label = "Session name", description = "Name of the Twilio session opened by the Connect action.", default_value = "Default", default_value_type = DataType.STRING)
            @NotEmpty
            String sessionName,

            @Idx(index = "2", type = AttributeType.TEXT)
            @Pkg(label = "Phone number", description = "Only this number (E.164).")
            String phoneNumber,

            @Idx(index = "3", type = AttributeType.TEXT)
            @Pkg(label = "Friendly name", description = "Only numbers with this name.")
            String friendlyName,

            @Idx(index = "4", type = AttributeType.NUMBER)
            @Pkg(label = "Maximum numbers", description = "Max 1,000.", default_value = "50", default_value_type = DataType.NUMBER)
            Double limit) {
        return ActionRunner.run(sessions, sessionName, "List your numbers", c -> {
            Params p = new Params().add("PhoneNumber", phoneNumber).add("FriendlyName", friendlyName);
            TwilioResponse r = TwilioHttp.getAll(c, "api", c.apiPath("IncomingPhoneNumbers.json"), p, "incoming_phone_numbers", Validate.limit(limit, 50, 1000));
            return Result.of(r).list("incoming_phone_numbers");
        });
    }

    public void setSessions(Map<String, Object> sessions) {
        this.sessions = sessions;
    }
}
