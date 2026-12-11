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

/** Builds TwiML that speaks a message (optionally after a pause) and hangs up. Pass the result to 'Make call'. */
@BotCommand
@CommandPkg(
        name = "buildSayTwiml",
        label = "TwiML: Build Say",
        description = "Builds TwiML that speaks a message (optionally after a pause) and hangs up. Pass the result to 'Make call'.",
        node_label = "Build Say TwiML",
        icon = "pkg.svg",
        comment = true,
        allowed_agent_targets = {AllowedTarget.WINDOWS, AllowedTarget.MAC_OS},
        return_type = DataType.STRING,
        return_label = "Assign the result to",
        return_description = "The TwiML document as text.",
        return_required = true)
public class BuildSayTwiml {

    private static final Logger logger = LogManager.getLogger(BuildSayTwiml.class);

    @Execute
    public StringValue execute(
            @Idx(index = "1", type = AttributeType.TEXTAREA)
            @Pkg(label = "Text to speak")
            @NotEmpty
            String text,

            @Idx(index = "2", type = AttributeType.TEXT)
            @Pkg(label = "Voice", description = "Optional Twilio voice, e.g. Polly.Joanna-Neural or alice.")
            String voice,

            @Idx(index = "3", type = AttributeType.TEXT)
            @Pkg(label = "Language", description = "Optional BCP-47 code, e.g. en-US.")
            String language,

            @Idx(index = "4", type = AttributeType.NUMBER)
            @Pkg(label = "Pause before speaking (seconds)", default_value = "0", default_value_type = DataType.NUMBER)
            Double pauseSeconds,

            @Idx(index = "5", type = AttributeType.CHECKBOX)
            @Pkg(label = "Hang up afterwards", default_value = "true", default_value_type = DataType.BOOLEAN)
            Boolean hangup) {
        try {
            int pause = pauseSeconds == null ? 0 : (int) Math.max(0, Math.min(pauseSeconds.longValue(), 60));
            return new StringValue(TwimlBuilder.say(text, voice, language, pause, !Boolean.FALSE.equals(hangup)));
        } catch (BotCommandException e) {
            throw e;
        } catch (IllegalArgumentException e) {
            throw new BotCommandException("Build Say" + " failed: " + e.getMessage());
        } catch (Exception e) {
            logger.error("Build Say" + " failed", e);
            throw new BotCommandException("Build Say" + " failed: " + e.getMessage(), e);
        }
    }
}
