package com.automationanywhere.botcommand.twilio.utils;

import java.net.http.HttpClient;
import java.nio.charset.StandardCharsets;
import java.time.Duration;
import java.util.Base64;

/**
 * An authenticated Twilio session. Owns the HTTP client and the credentials for the lifetime of a
 * bot run; {@link #close()} drops the credential header so the secret is not kept after Disconnect.
 */
public final class TwilioConnection implements AutoCloseable {

    private final String accountSid;
    private volatile String authHeader;
    private final String region;
    private final String edge;
    private final int timeoutSeconds;
    private final int maxRetries;
    private final boolean raiseOnError;
    private final HttpClient http;
    /** Test hook: when set, every product resolves to this base URL (e.g. http://localhost:1234). */
    private final String baseUrlOverride;

    public TwilioConnection(String accountSid, String authUser, String authSecret, String region, String edge,
                            int timeoutSeconds, int maxRetries, boolean raiseOnError, String baseUrlOverride) {
        this.accountSid = accountSid;
        this.authHeader = "Basic " + Base64.getEncoder()
                .encodeToString((authUser + ":" + authSecret).getBytes(StandardCharsets.UTF_8));
        this.region = region == null ? "" : region.trim().toLowerCase();
        this.edge = edge == null ? "" : edge.trim().toLowerCase();
        this.timeoutSeconds = timeoutSeconds;
        this.maxRetries = maxRetries;
        this.raiseOnError = raiseOnError;
        this.baseUrlOverride = baseUrlOverride;
        this.http = HttpClient.newBuilder()
                .connectTimeout(Duration.ofSeconds(Math.min(timeoutSeconds, 30)))
                .followRedirects(HttpClient.Redirect.NEVER) // redirects are followed by hand so credentials never leave twilio.com
                .build();
    }

    public String accountSid() { return accountSid; }
    public int timeoutSeconds() { return timeoutSeconds; }
    public int maxRetries() { return maxRetries; }
    public boolean raiseOnError() { return raiseOnError; }
    public HttpClient http() { return http; }

    String authHeader() {
        String h = authHeader;
        if (h == null) {
            throw new IllegalStateException("This Twilio session has been disconnected.");
        }
        return h;
    }

    /** Base URL for a product subdomain, honoring the optional region/edge (e.g. api.sydney.au1.twilio.com). */
    public String baseUrl(String product) {
        if (baseUrlOverride != null) {
            return baseUrlOverride;
        }
        StringBuilder host = new StringBuilder(product);
        if (!edge.isEmpty() && !region.isEmpty()) {
            host.append('.').append(edge).append('.').append(region);
        }
        return "https://" + host + ".twilio.com";
    }

    /** Path under the 2010-04-01 REST API for this account, e.g. {@code apiPath("Messages.json")}. */
    public String apiPath(String resource) {
        return "/2010-04-01/Accounts/" + accountSid + "/" + resource;
    }

    @Override
    public void close() {
        authHeader = null;
    }
}
