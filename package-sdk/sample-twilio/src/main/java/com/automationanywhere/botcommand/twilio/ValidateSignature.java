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

/** Checks that a webhook request really came from Twilio by verifying its X-Twilio-Signature header. */
@BotCommand
@CommandPkg(
        name = "validateSignature",
        label = "Security: Validate request signature",
        description = "Checks that a webhook request really came from Twilio by verifying its X-Twilio-Signature header.",
        node_label = "Validate Twilio signature for {{url}}",
        icon = "pkg.svg",
        comment = true,
        allowed_agent_targets = {AllowedTarget.WINDOWS, AllowedTarget.MAC_OS},
        return_type = DataType.BOOLEAN,
        return_label = "Assign the result to",
        return_description = "True when the signature matches the URL and parameters.",
        return_required = true)
public class ValidateSignature {

    private static final Logger logger = LogManager.getLogger(ValidateSignature.class);

    @Execute
    public BooleanValue execute(
            @Idx(index = "1", type = AttributeType.CREDENTIAL)
            @Pkg(label = "Auth token", description = "The account Auth Token (not an API key secret) used to sign requests.")
            @NotEmpty
            @CredentialAllowPassword
            SecureString authToken,

            @Idx(index = "2", type = AttributeType.TEXT)
            @Pkg(label = "Full request URL", description = "Exactly the URL Twilio called, including query string.")
            @NotEmpty
            String url,

            @Idx(index = "3", type = AttributeType.TEXT)
            @Pkg(label = "X-Twilio-Signature header")
            @NotEmpty
            String signature,

            @Idx(index = "4", type = AttributeType.DICTIONARY)
            @Pkg(label = "POST parameters", description = "The form fields Twilio posted. Leave empty for GET requests and JSON webhooks.")
            Map<String, Value> params,

            @Idx(index = "5", type = AttributeType.TEXTAREA)
            @Pkg(label = "Raw JSON body", description = "For webhooks sent as application/json: the unmodified request body. Twilio signs a SHA-256 of it (the bodySHA256 URL parameter) instead of form fields.")
            String rawBody) {
        try {
            Map<String, List<String>> form = new LinkedHashMap<>();
            if (params != null) {
                for (Map.Entry<String, Value> e : params.entrySet()) {
                    form.computeIfAbsent(e.getKey(), k -> new ArrayList<>())
                            .add(e.getValue() == null || e.getValue().get() == null ? "" : String.valueOf(e.getValue().get()));
                }
            }
            boolean ok = Validate.blank(rawBody)
                    ? SignatureValidator.validate(authToken.getInsecureString(), url, form, signature)
                    : SignatureValidator.validateJsonBody(authToken.getInsecureString(), url, rawBody, signature);
            logger.info("Twilio signature validation for {}: {}", url, ok ? "valid" : "INVALID");
            return new BooleanValue(ok);
        } catch (BotCommandException e) {
            throw e;
        } catch (IllegalArgumentException e) {
            throw new BotCommandException("Validate request signature" + " failed: " + e.getMessage());
        } catch (Exception e) {
            logger.error("Validate request signature" + " failed", e);
            throw new BotCommandException("Validate request signature" + " failed: " + e.getMessage(), e);
        }
    }
}
