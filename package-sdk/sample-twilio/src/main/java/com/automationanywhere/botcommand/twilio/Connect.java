package com.automationanywhere.botcommand.twilio;

import com.automationanywhere.botcommand.data.Value;
import com.automationanywhere.botcommand.data.impl.DictionaryValue;
import com.automationanywhere.botcommand.data.impl.StringValue;
import com.automationanywhere.botcommand.exception.BotCommandException;
import com.automationanywhere.botcommand.twilio.utils.*;
import com.automationanywhere.commandsdk.annotations.*;
import com.automationanywhere.commandsdk.annotations.rules.CredentialAllowPassword;
import com.automationanywhere.commandsdk.annotations.rules.NotEmpty;
import com.automationanywhere.commandsdk.model.AllowedTarget;
import com.automationanywhere.commandsdk.model.AttributeType;
import com.automationanywhere.commandsdk.model.DataType;
import com.automationanywhere.core.security.SecureString;
import org.apache.logging.log4j.LogManager;
import org.apache.logging.log4j.Logger;

import java.util.LinkedHashMap;
import java.util.Map;

/** Opens an authenticated Twilio session that every other Twilio action in the bot reuses. */
@BotCommand
@CommandPkg(
        name = "connect",
        label = "Connect",
        description = "Opens a Twilio session with an Account SID and Auth Token (or API Key). Other Twilio actions use it by session name. Use the Credential Vault for the secret.",
        node_label = "Connect to Twilio account {{accountSid}} as session {{sessionName}}",
        icon = "pkg.svg",
        comment = true,
        allowed_agent_targets = {AllowedTarget.WINDOWS, AllowedTarget.MAC_OS},
        return_type = DataType.DICTIONARY,
        return_sub_type = DataType.STRING,
        return_label = "Assign the account details to",
        return_description = "Dictionary with account_sid, account_name, account_type (Trial/Full), account_status, auth_mode and session.",
        return_required = false)
public class Connect {

    private static final Logger logger = LogManager.getLogger(Connect.class);

    @Sessions
    private Map<String, Object> sessions;

    @Execute
    public DictionaryValue execute(
            @Idx(index = "1", type = AttributeType.TEXT)
            @Pkg(label = "Session name", description = "Name used by later Twilio actions to find this session.",
                    default_value = "Default", default_value_type = DataType.STRING)
            @NotEmpty String sessionName,

            @Idx(index = "2", type = AttributeType.TEXT)
            @Pkg(label = "Account SID", description = "AC... from the Twilio Console. For a subaccount, use the subaccount's SID.")
            @NotEmpty String accountSid,

            @Idx(index = "3", type = AttributeType.CREDENTIAL)
            @Pkg(label = "Auth Token or API Key Secret", description = "Pick a Credential Vault attribute (recommended) or, for testing, a plain string or Credential variable. Use the API Key Secret when an API Key SID is entered below.")
            @NotEmpty @CredentialAllowPassword SecureString authToken,

            @Idx(index = "4", type = AttributeType.TEXT)
            @Pkg(label = "API Key SID (optional)", description = "SK... Recommended: authenticate with a revocable API Key instead of the master Auth Token.")
            String apiKeySid,

            @Idx(index = "5", type = AttributeType.TEXT)
            @Pkg(label = "Region (optional)", description = "Data residency region such as au1 or ie1. Requires an Edge and API Key authentication.")
            String region,

            @Idx(index = "6", type = AttributeType.TEXT)
            @Pkg(label = "Edge (optional)", description = "Edge location such as sydney or dublin. Use together with Region.")
            String edge,

            @Idx(index = "7", type = AttributeType.NUMBER)
            @Pkg(label = "Timeout (seconds)", description = "Per-request timeout (1-300).",
                    default_value = "30", default_value_type = DataType.NUMBER)
            Double timeoutSeconds,

            @Idx(index = "8", type = AttributeType.NUMBER)
            @Pkg(label = "Max retries", description = "Retries on HTTP 429 (and 502/503/504 for reads) with backoff (0-6). Sends are never retried on server errors.",
                    default_value = "2", default_value_type = DataType.NUMBER)
            Double maxRetries,

            @Idx(index = "9", type = AttributeType.SELECT, options = {
                    @Idx.Option(index = "9.1", pkg = @Pkg(label = "Fail the bot", value = "raise")),
                    @Idx.Option(index = "9.2", pkg = @Pkg(label = "Return status=error in the result", value = "return"))
            })
            @Pkg(label = "When Twilio returns an error", description = "Fail the bot step, or let the bot inspect error_code / error_message and branch.",
                    default_value = "raise", default_value_type = DataType.STRING)
            @NotEmpty String onError,

            @Idx(index = "10", type = AttributeType.CHECKBOX)
            @Pkg(label = "Verify credentials now", description = "Fetches the account once so bad credentials fail here, not later.",
                    default_value = "true", default_value_type = DataType.BOOLEAN)
            Boolean verifyNow) {

        logger.info("Connect started - session={} account={}", sessionName, accountSid);
        try {
            String sid = Validate.sid("Account SID", accountSid, "AC");
            String keySid = Validate.orEmpty(apiKeySid);
            String user = sid;
            if (!keySid.isEmpty()) {
                user = Validate.sid("API Key SID", keySid, "SK");
            }
            boolean regional = !Validate.blank(region) || !Validate.blank(edge);
            if (regional && (Validate.blank(region) || Validate.blank(edge))) {
                throw new BotCommandException("Region and Edge must be filled in together (for example Region au1, Edge sydney).");
            }
            if (regional && keySid.isEmpty()) {
                throw new BotCommandException("Regional edges only accept API Key authentication. Enter an API Key SID.");
            }
            int timeout = Validate.limit(timeoutSeconds, 30, 300);
            int retries = maxRetries == null ? 2 : (int) Math.max(0, Math.min(maxRetries.longValue(), 6));

            TwilioConnection conn = new TwilioConnection(sid, user, authToken.getInsecureString(), region, edge,
                    timeout, retries, !"return".equals(onError), null);

            Map<String, String> info = new LinkedHashMap<>();
            info.put("session", sessionName);
            info.put("account_sid", sid);
            info.put("auth_mode", keySid.isEmpty() ? "auth_token" : "api_key");
            if (!Boolean.FALSE.equals(verifyNow)) {
                TwilioResponse r;
                try {
                    r = TwilioHttp.get(conn, "api", "/2010-04-01/Accounts/" + sid + ".json", null);
                } catch (Exception e) {
                    conn.close();
                    throw e;
                }
                if (!r.ok()) {
                    conn.close();
                    String hint = r.status() == 401
                            ? "Twilio rejected the credentials. Check the Account SID matches the Auth Token (or API Key SID/Secret)."
                            : "Twilio returned HTTP " + r.status() + " " + r.errorMessage();
                    throw new BotCommandException("Connect failed: " + hint);
                }
                info.put("account_name", Json.str(r.object(), "friendly_name"));
                info.put("account_type", Json.str(r.object(), "type"));
                info.put("account_status", Json.str(r.object(), "status"));
            }

            Object previous = sessions.put(sessionName, conn);
            if (previous instanceof TwilioConnection) {
                ((TwilioConnection) previous).close(); // reconnecting under the same name replaces the old session
            }
            logger.info("Connect completed - session={} mode={}", sessionName, info.get("auth_mode"));

            Map<String, Value> out = new LinkedHashMap<>();
            info.forEach((k, v) -> out.put(k, new StringValue(v)));
            return new DictionaryValue(out);
        } catch (BotCommandException e) {
            throw e;
        } catch (IllegalArgumentException e) {
            throw new BotCommandException("Connect failed: " + e.getMessage());
        } catch (Exception e) {
            logger.error("Connect failed", e);
            throw new BotCommandException("Connect failed: could not reach Twilio (" + e.getMessage() + "). Check network access to api.twilio.com.", e);
        }
    }

    public void setSessions(Map<String, Object> sessions) {
        this.sessions = sessions;
    }
}
