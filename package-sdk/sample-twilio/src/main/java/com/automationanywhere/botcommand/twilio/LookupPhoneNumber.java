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

/** Validates and formats a phone number and optionally adds line type, caller name, SIM swap and other data packages. */
@BotCommand
@CommandPkg(
        name = "lookupPhoneNumber",
        label = "Lookup: Look up phone number",
        description = "Validates and formats a phone number and optionally adds line type, caller name, SIM swap and other data packages.",
        node_label = "Look up {{phoneNumber}}",
        icon = "pkg.svg",
        comment = true,
        allowed_agent_targets = {AllowedTarget.WINDOWS, AllowedTarget.MAC_OS},
        return_type = DataType.DICTIONARY,
        return_sub_type = DataType.STRING,
        return_label = "Assign the result to",
        return_description = "Dictionary with valid, national_format, country_code, requested data packages and the standard envelope keys.",
        return_required = true)
public class LookupPhoneNumber {

    private static final Logger logger = LogManager.getLogger(LookupPhoneNumber.class);

    @Sessions
    private Map<String, Object> sessions;

    @Execute
    public DictionaryValue execute(
            @Idx(index = "1", type = AttributeType.TEXT)
            @Pkg(label = "Session name", description = "Name of the Twilio session opened by the Connect action.", default_value = "Default", default_value_type = DataType.STRING)
            @NotEmpty
            String sessionName,

            @Idx(index = "2", type = AttributeType.TEXT)
            @Pkg(label = "Phone number", description = "E.164 (+15551234567) or national format together with a Country code.")
            @NotEmpty
            String phoneNumber,

            @Idx(index = "3", type = AttributeType.TEXT)
            @Pkg(label = "Data packages", description = "Comma-separated, e.g. line_type_intelligence,caller_name,sim_swap,call_forwarding,identity_match,sms_pumping_risk. Some are billed per lookup.")
            String fields,

            @Idx(index = "4", type = AttributeType.TEXT)
            @Pkg(label = "Country code", description = "ISO 3166 alpha-2 (e.g. US) when the number is not in E.164.")
            String countryCode) {
        return ActionRunner.run(sessions, sessionName, "Look up phone number", c -> {
            String number = Validate.segment("Phone number", phoneNumber).replace(" ", "");
            Params q = new Params().add("Fields", fields).add("CountryCode", countryCode);
            String encoded = java.net.URLEncoder.encode(number, java.nio.charset.StandardCharsets.UTF_8);
            TwilioResponse r = TwilioHttp.get(c, "lookups", "/v2/PhoneNumbers/" + encoded, q);
            return Result.of(r).pick("phone_number", "valid", "country_code", "calling_country_code", "national_format",
                    "line_type_intelligence", "caller_name", "sim_swap", "call_forwarding", "live_activity",
                    "identity_match", "reassigned_number", "sms_pumping_risk", "phone_number_quality_score", "validation_errors");
        });
    }

    public void setSessions(Map<String, Object> sessions) {
        this.sessions = sessions;
    }
}
