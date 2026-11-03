package com.automationanywhere.botcommand.twilio.utils;

import com.automationanywhere.botcommand.data.impl.DictionaryValue;
import com.automationanywhere.botcommand.exception.BotCommandException;
import org.apache.logging.log4j.LogManager;
import org.apache.logging.log4j.Logger;

import java.io.IOException;
import java.net.http.HttpTimeoutException;
import java.util.Map;

/**
 * Runs one Twilio operation with the package-wide conventions: session lookup, input errors
 * reported as bot-author errors, Twilio API errors turned into either a thrown
 * {@link BotCommandException} or an {@code error} envelope (the session's "On API error" choice).
 */
public final class ActionRunner {

    private static final Logger logger = LogManager.getLogger(ActionRunner.class);

    @FunctionalInterface
    public interface Operation {
        Result execute(TwilioConnection connection) throws Exception;
    }

    private ActionRunner() {}

    public static TwilioConnection connection(Map<String, Object> sessions, String sessionName) {
        Object o = sessions == null ? null : sessions.get(sessionName);
        if (o instanceof TwilioConnection) {
            return (TwilioConnection) o;
        }
        throw new BotCommandException("No open Twilio session named '" + sessionName
                + "'. Add a 'Connect' action earlier in the bot (with the same session name) before using this action.");
    }

    public static DictionaryValue run(Map<String, Object> sessions, String sessionName, String action, Operation op) {
        TwilioConnection c = connection(sessions, sessionName);
        long started = System.currentTimeMillis();
        logger.info("{} started (session {})", action, sessionName);
        try {
            Result r = op.execute(c);
            TwilioResponse resp = r.response();
            if (resp.ok()) {
                logger.info("{} completed - HTTP {} in {} ms", action, resp.status(), resp.elapsedMs());
                return DictionaryHelper.success(resp, r.fields());
            }
            String message = describe(action, resp);
            logger.warn("{}", message);
            if (c.raiseOnError()) {
                throw new BotCommandException(message);
            }
            return DictionaryHelper.error(resp, r.fields(), message);
        } catch (BotCommandException e) {
            throw e;
        } catch (IllegalArgumentException | IllegalStateException e) {
            throw new BotCommandException(action + " failed: " + e.getMessage());
        } catch (InterruptedException e) {
            Thread.currentThread().interrupt();
            throw new BotCommandException(action + " was interrupted before Twilio responded.");
        } catch (IOException e) {
            String message = e instanceof HttpTimeoutException
                    ? action + " timed out after " + c.timeoutSeconds() + "s waiting for Twilio. Increase the timeout on the Connect action or retry."
                    : action + " could not reach Twilio: " + e.getMessage() + ". Check network/proxy access to *.twilio.com.";
            logger.error("{} failed", action, e);
            if (c.raiseOnError()) {
                throw new BotCommandException(message, e);
            }
            return DictionaryHelper.failure(message, System.currentTimeMillis() - started);
        } catch (Exception e) {
            logger.error("{} failed", action, e);
            throw new BotCommandException(action + " failed: " + e.getMessage(), e);
        }
    }

    static String describe(String action, TwilioResponse r) {
        StringBuilder sb = new StringBuilder(action).append(" failed: HTTP ").append(r.status());
        String code = r.errorCode();
        String msg = r.errorMessage();
        if (!code.isEmpty()) {
            sb.append(", Twilio error ").append(code);
        }
        if (!msg.isEmpty()) {
            sb.append(" - ").append(msg);
        } else if (!r.body().isEmpty()) {
            sb.append(" - ").append(r.body().length() > 200 ? r.body().substring(0, 200) + "..." : r.body());
        }
        String more = r.errorMoreInfo();
        if (!more.isEmpty()) {
            sb.append(". More info: ").append(more);
        }
        switch (r.status()) {
            case 401:
                sb.append(". Check the Account SID and Auth Token (or API Key SID and Secret) on the Connect action.");
                break;
            case 403:
                sb.append(". The credentials are valid but not permitted to do this (trial limits, geo permissions or API key scope).");
                break;
            case 404:
                sb.append(". The resource was not found; check the SID and that it belongs to this account.");
                break;
            case 429:
                sb.append(". Twilio rate-limited the request after retries; slow the bot down or raise 'Max retries' on Connect.");
                break;
            default:
                break;
        }
        return sb.toString();
    }
}
