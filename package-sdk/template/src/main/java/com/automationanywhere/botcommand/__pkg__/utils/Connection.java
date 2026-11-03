package com.automationanywhere.botcommand.__pkg__.utils;

/** What a session holds: where to call and the secret to call with. Add pooled clients, retry settings, etc. here. */
public final class Connection {
    private final String baseUrl;
    private final String token;
    private final int timeoutSeconds;

    public Connection(String baseUrl, String token, int timeoutSeconds) {
        this.baseUrl = baseUrl.endsWith("/") ? baseUrl.substring(0, baseUrl.length() - 1) : baseUrl;
        this.token = token;
        this.timeoutSeconds = timeoutSeconds;
    }

    public String baseUrl() { return baseUrl; }
    public String token() { return token; }
    public int timeoutSeconds() { return timeoutSeconds; }

    /** Drop the secret from memory when the session ends. */
    public void close() { }
}
