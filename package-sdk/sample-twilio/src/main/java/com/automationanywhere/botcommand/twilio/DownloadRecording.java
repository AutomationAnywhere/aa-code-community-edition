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

/** Downloads a recording's audio (MP3 or WAV) to a local folder. */
@BotCommand
@CommandPkg(
        name = "downloadRecording",
        label = "Voice: Download recording",
        description = "Downloads a recording's audio (MP3 or WAV) to a local folder.",
        node_label = "Download recording {{recordingSid}} to {{folder}}",
        icon = "pkg.svg",
        comment = true,
        allowed_agent_targets = {AllowedTarget.WINDOWS, AllowedTarget.MAC_OS},
        return_type = DataType.DICTIONARY,
        return_sub_type = DataType.STRING,
        return_label = "Assign the result to",
        return_description = "Dictionary with path, bytes and the standard envelope keys.",
        return_required = true)
public class DownloadRecording {

    private static final Logger logger = LogManager.getLogger(DownloadRecording.class);

    @Sessions
    private Map<String, Object> sessions;

    @Execute
    public DictionaryValue execute(
            @Idx(index = "1", type = AttributeType.TEXT)
            @Pkg(label = "Session name", description = "Name of the Twilio session opened by the Connect action.", default_value = "Default", default_value_type = DataType.STRING)
            @NotEmpty
            String sessionName,

            @Idx(index = "2", type = AttributeType.TEXT)
            @Pkg(label = "Recording SID", description = "RE...")
            @NotEmpty
            String recordingSid,

            @Idx(index = "3", type = AttributeType.SELECT, options = {
                    @Idx.Option(index = "3.1", pkg = @Pkg(label = "MP3", value = "mp3")),
                    @Idx.Option(index = "3.2", pkg = @Pkg(label = "WAV", value = "wav"))
            })
            @Pkg(label = "Format", default_value = "mp3", default_value_type = DataType.STRING)
            @NotEmpty
            String format,

            @Idx(index = "4", type = AttributeType.TEXT)
            @Pkg(label = "Destination folder", description = "Created if it does not exist.")
            @NotEmpty
            String folder,

            @Idx(index = "5", type = AttributeType.TEXT)
            @Pkg(label = "File name", description = "Defaults to the recording SID plus the extension.")
            String fileName) {
        return ActionRunner.run(sessions, sessionName, "Download recording", c -> {
            String sid = Validate.sid("Recording SID", recordingSid, "RE");
            String ext = "wav".equals(format) ? "wav" : "mp3";
            String name = Validate.blank(fileName) ? sid + "." + ext : fileName.trim();
            if (!Paths.get(name).getFileName().toString().equals(name)) {
                throw new IllegalArgumentException("File name must not contain a folder path: '" + name + "'.");
            }
            long started = System.currentTimeMillis();
            byte[] audio = TwilioHttp.download(c, URI.create(c.baseUrl("api") + c.apiPath("Recordings/" + sid + "." + ext)));
            Path dir = Paths.get(Validate.required("Destination folder", folder));
            Files.createDirectories(dir);
            Path target = dir.resolve(name);
            Files.write(target, audio);
            JsonObject o = new JsonObject();
            o.addProperty("path", target.toString());
            o.addProperty("bytes", audio.length);
            TwilioResponse r = new TwilioResponse(200, o.toString(), null, System.currentTimeMillis() - started);
            return Result.of(r).put("path", target.toString()).put("bytes", String.valueOf(audio.length));
        });
    }

    public void setSessions(Map<String, Object> sessions) {
        this.sessions = sessions;
    }
}
