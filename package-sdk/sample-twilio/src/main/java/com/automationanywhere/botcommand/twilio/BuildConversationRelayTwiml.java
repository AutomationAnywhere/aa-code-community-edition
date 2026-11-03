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

/** Builds TwiML that connects a call to a ConversationRelay WebSocket (Twilio handles speech-to-text, text-to-speech and barge-in). Pass the result to 'Make call' or return it from a webhook. */
@BotCommand
@CommandPkg(
        name = "buildConversationRelayTwiml",
        label = "TwiML: Build ConversationRelay",
        description = "Builds TwiML that connects a call to a ConversationRelay WebSocket (Twilio handles speech-to-text, text-to-speech and barge-in). Pass the result to 'Make call' or return it from a webhook.",
        node_label = "Build ConversationRelay TwiML for {{url}}",
        icon = "pkg.svg",
        comment = true,
        allowed_agent_targets = {AllowedTarget.WINDOWS, AllowedTarget.MAC_OS},
        return_type = DataType.STRING,
        return_label = "Assign the result to",
        return_description = "The TwiML document as text.",
        return_required = true)
public class BuildConversationRelayTwiml {

    private static final Logger logger = LogManager.getLogger(BuildConversationRelayTwiml.class);

    @Execute
    public StringValue execute(
            @Idx(index = "1", type = AttributeType.TEXT)
            @Pkg(label = "WebSocket URL", description = "Your agent's wss:// endpoint.")
            @NotEmpty
            String url,

            @Idx(index = "2", type = AttributeType.TEXT)
            @Pkg(label = "Welcome greeting", description = "Spoken to the caller as soon as the call connects.")
            String welcomeGreeting,

            @Idx(index = "3", type = AttributeType.TEXT)
            @Pkg(label = "Language", description = "BCP-47 code for speech-to-text and text-to-speech.", default_value = "en-US", default_value_type = DataType.STRING)
            String language,

            @Idx(index = "4", type = AttributeType.SELECT, options = {
                    @Idx.Option(index = "4.1", pkg = @Pkg(label = "Twilio default (ElevenLabs)", value = "default")),
                    @Idx.Option(index = "4.2", pkg = @Pkg(label = "ElevenLabs", value = "ElevenLabs")),
                    @Idx.Option(index = "4.3", pkg = @Pkg(label = "Google", value = "Google")),
                    @Idx.Option(index = "4.4", pkg = @Pkg(label = "Amazon", value = "Amazon"))
            })
            @Pkg(label = "Text-to-speech provider", default_value = "default", default_value_type = DataType.STRING)
            String ttsProvider,

            @Idx(index = "5", type = AttributeType.TEXT)
            @Pkg(label = "Voice", description = "Voice name or ID for the chosen provider.")
            String voice,

            @Idx(index = "6", type = AttributeType.SELECT, options = {
                    @Idx.Option(index = "6.1", pkg = @Pkg(label = "Twilio default (Deepgram)", value = "default")),
                    @Idx.Option(index = "6.2", pkg = @Pkg(label = "Deepgram", value = "Deepgram")),
                    @Idx.Option(index = "6.3", pkg = @Pkg(label = "Google", value = "Google"))
            })
            @Pkg(label = "Speech-to-text provider", default_value = "default", default_value_type = DataType.STRING)
            String transcriptionProvider,

            @Idx(index = "7", type = AttributeType.TEXT)
            @Pkg(label = "Speech model", description = "Provider-specific model, e.g. nova-3-general.")
            String speechModel,

            @Idx(index = "8", type = AttributeType.TEXT)
            @Pkg(label = "Hints", description = "Comma-separated words or phrases (names, products) to improve transcription.")
            String hints,

            @Idx(index = "9", type = AttributeType.SELECT, options = {
                    @Idx.Option(index = "9.1", pkg = @Pkg(label = "Twilio default (any)", value = "default")),
                    @Idx.Option(index = "9.2", pkg = @Pkg(label = "Speech or keypress", value = "any")),
                    @Idx.Option(index = "9.3", pkg = @Pkg(label = "Speech only", value = "speech")),
                    @Idx.Option(index = "9.4", pkg = @Pkg(label = "Keypress only", value = "dtmf")),
                    @Idx.Option(index = "9.5", pkg = @Pkg(label = "Not interruptible", value = "none"))
            })
            @Pkg(label = "Barge-in", default_value = "default", default_value_type = DataType.STRING)
            String interruptible,

            @Idx(index = "10", type = AttributeType.CHECKBOX)
            @Pkg(label = "Report keypresses (DTMF)", default_value = "false", default_value_type = DataType.BOOLEAN)
            Boolean dtmfDetection,

            @Idx(index = "11", type = AttributeType.TEXT)
            @Pkg(label = "Intelligence service", description = "Conversational Intelligence service SID or unique name to attach to the call.")
            String intelligenceService,

            @Idx(index = "12", type = AttributeType.TEXT)
            @Pkg(label = "Action URL", description = "Called when the session ends, with the session status and any handoff data.")
            String connectAction,

            @Idx(index = "13", type = AttributeType.DICTIONARY)
            @Pkg(label = "Custom parameters", description = "Name/value pairs delivered to your WebSocket in the setup message as customParameters.")
            Map<String, Value> parameters) {
        try {
            Map<String, String> attrs = new LinkedHashMap<>();
            attrs.put("url", url);
            attrs.put("welcomeGreeting", welcomeGreeting);
            attrs.put("language", language);
            if (!"default".equals(ttsProvider)) { attrs.put("ttsProvider", ttsProvider); }
            attrs.put("voice", voice);
            if (!"default".equals(transcriptionProvider)) { attrs.put("transcriptionProvider", transcriptionProvider); }
            attrs.put("speechModel", speechModel);
            attrs.put("hints", hints);
            if (!"default".equals(interruptible)) { attrs.put("interruptible", interruptible); }
            if (Boolean.TRUE.equals(dtmfDetection)) { attrs.put("dtmfDetection", "true"); }
            attrs.put("intelligenceService", intelligenceService);
            Map<String, String> params = new LinkedHashMap<>();
            if (parameters != null) {
                for (Map.Entry<String, Value> e : parameters.entrySet()) {
                    params.put(e.getKey(), e.getValue() == null || e.getValue().get() == null ? "" : String.valueOf(e.getValue().get()));
                }
            }
            String twiml = TwimlBuilder.conversationRelay(connectAction, attrs, params);
            logger.info("Built ConversationRelay TwiML for {}", url);
            return new StringValue(twiml);
        } catch (BotCommandException e) {
            throw e;
        } catch (IllegalArgumentException e) {
            throw new BotCommandException("Build ConversationRelay" + " failed: " + e.getMessage());
        } catch (Exception e) {
            logger.error("Build ConversationRelay" + " failed", e);
            throw new BotCommandException("Build ConversationRelay" + " failed: " + e.getMessage(), e);
        }
    }
}
