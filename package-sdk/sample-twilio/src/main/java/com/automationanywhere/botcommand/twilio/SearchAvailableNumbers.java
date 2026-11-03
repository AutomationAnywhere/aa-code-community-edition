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

/** Searches for phone numbers you could buy (local, toll-free or mobile). Searching is free; buying is a separate action. */
@BotCommand
@CommandPkg(
        name = "searchAvailableNumbers",
        label = "Numbers: Search available numbers",
        description = "Searches for phone numbers you could buy (local, toll-free or mobile). Searching is free; buying is a separate action.",
        node_label = "Search {{numberType}} numbers in {{country}}",
        icon = "pkg.svg",
        comment = true,
        allowed_agent_targets = {AllowedTarget.WINDOWS, AllowedTarget.MAC_OS},
        return_type = DataType.DICTIONARY,
        return_sub_type = DataType.STRING,
        return_label = "Assign the result to",
        return_description = "Dictionary with items (JSON array of available numbers), count and the standard envelope keys.",
        return_required = true)
public class SearchAvailableNumbers {

    private static final Logger logger = LogManager.getLogger(SearchAvailableNumbers.class);

    @Sessions
    private Map<String, Object> sessions;

    @Execute
    public DictionaryValue execute(
            @Idx(index = "1", type = AttributeType.TEXT)
            @Pkg(label = "Session name", description = "Name of the Twilio session opened by the Connect action.", default_value = "Default", default_value_type = DataType.STRING)
            @NotEmpty
            String sessionName,

            @Idx(index = "2", type = AttributeType.TEXT)
            @Pkg(label = "Country", description = "ISO 3166 alpha-2, e.g. US.", default_value = "US", default_value_type = DataType.STRING)
            @NotEmpty
            String country,

            @Idx(index = "3", type = AttributeType.SELECT, options = {
                    @Idx.Option(index = "3.1", pkg = @Pkg(label = "Local", value = "Local")),
                    @Idx.Option(index = "3.2", pkg = @Pkg(label = "Toll-free", value = "TollFree")),
                    @Idx.Option(index = "3.3", pkg = @Pkg(label = "Mobile", value = "Mobile"))
            })
            @Pkg(label = "Number type", default_value = "Local", default_value_type = DataType.STRING)
            @NotEmpty
            String numberType,

            @Idx(index = "4", type = AttributeType.TEXT)
            @Pkg(label = "Area code", description = "US/Canada only, e.g. 937.")
            String areaCode,

            @Idx(index = "5", type = AttributeType.TEXT)
            @Pkg(label = "Contains digits or letters", description = "Pattern such as 555 or 1***2.")
            String contains,

            @Idx(index = "6", type = AttributeType.CHECKBOX)
            @Pkg(label = "SMS capable", default_value = "false", default_value_type = DataType.BOOLEAN)
            Boolean smsEnabled,

            @Idx(index = "7", type = AttributeType.CHECKBOX)
            @Pkg(label = "Voice capable", default_value = "false", default_value_type = DataType.BOOLEAN)
            Boolean voiceEnabled,

            @Idx(index = "8", type = AttributeType.CHECKBOX)
            @Pkg(label = "MMS capable", default_value = "false", default_value_type = DataType.BOOLEAN)
            Boolean mmsEnabled,

            @Idx(index = "9", type = AttributeType.NUMBER)
            @Pkg(label = "Maximum results", description = "Max 100.", default_value = "10", default_value_type = DataType.NUMBER)
            Double limit) {
        return ActionRunner.run(sessions, sessionName, "Search available numbers", c -> {
            String cc = Validate.segment("Country", country).toUpperCase();
            if (cc.length() != 2) {
                throw new IllegalArgumentException("Country must be a two-letter ISO code such as US.");
            }
            Params p = new Params().add("AreaCode", areaCode).add("Contains", contains);
            if (Boolean.TRUE.equals(smsEnabled)) { p.add("SmsEnabled", true); }
            if (Boolean.TRUE.equals(voiceEnabled)) { p.add("VoiceEnabled", true); }
            if (Boolean.TRUE.equals(mmsEnabled)) { p.add("MmsEnabled", true); }
            TwilioResponse r = TwilioHttp.getAll(c, "api", c.apiPath("AvailablePhoneNumbers/" + cc + "/" + numberType + ".json"), p,
                    "available_phone_numbers", Validate.limit(limit, 10, 100));
            return Result.of(r).list("available_phone_numbers");
        });
    }

    public void setSessions(Map<String, Object> sessions) {
        this.sessions = sessions;
    }
}
