package com.automationanywhere.botcommand.twilio.utils;

import com.google.gson.JsonArray;
import com.google.gson.JsonElement;
import com.google.gson.JsonObject;
import org.apache.logging.log4j.LogManager;
import org.apache.logging.log4j.Logger;

import java.io.IOException;
import java.net.URI;
import java.net.http.HttpRequest;
import java.net.http.HttpResponse;
import java.time.Duration;
import java.util.HashMap;
import java.util.Map;

/**
 * Executes requests against Twilio with the retry behavior Twilio recommends: back off on 429, and
 * on 502/503/504 for requests that are safe to repeat. A POST is never retried on a server error
 * because the first attempt may already have sent the message or placed the call.
 */
public final class TwilioHttp {

    private static final Logger logger = LogManager.getLogger(TwilioHttp.class);
    private static final String USER_AGENT = "aa-twilio-package/1.0 (Automation Anywhere A360)";
    private static final int MAX_PAGES = 200;

    private TwilioHttp() {}

    public static TwilioResponse get(TwilioConnection c, String product, String path, Params query) throws IOException, InterruptedException {
        return execute(c, "GET", uri(c, product, path, query), null, null);
    }

    public static TwilioResponse post(TwilioConnection c, String product, String path, Params form) throws IOException, InterruptedException {
        return execute(c, "POST", uri(c, product, path, null), form == null ? "" : form.encode(), "application/x-www-form-urlencoded");
    }

    public static TwilioResponse delete(TwilioConnection c, String product, String path) throws IOException, InterruptedException {
        return execute(c, "DELETE", uri(c, product, path, null), null, null);
    }

    public static URI uri(TwilioConnection c, String product, String path, Params query) {
        String p = path.startsWith("/") ? path : "/" + path;
        if (p.contains("://") || p.contains("@")) {
            throw new IllegalArgumentException("Path must be a relative Twilio API path such as /2010-04-01/Accounts/..., but was '" + p + "'.");
        }
        String q = query == null || query.isEmpty() ? "" : (p.contains("?") ? "&" : "?") + query.encode();
        return URI.create(c.baseUrl(Validate.product(product)) + p + q);
    }

    public static TwilioResponse execute(TwilioConnection c, String method, URI uri, String body, String contentType)
            throws IOException, InterruptedException {
        assertTwilioHost(c, uri);
        int attempts = c.maxRetries() + 1;
        TwilioResponse last = null;
        for (int attempt = 0; attempt < attempts; attempt++) {
            long started = System.currentTimeMillis();
            HttpRequest.Builder rb = HttpRequest.newBuilder(uri)
                    .timeout(Duration.ofSeconds(c.timeoutSeconds()))
                    .header("Authorization", c.authHeader())
                    .header("Accept", "application/json")
                    .header("User-Agent", USER_AGENT);
            if (body != null) {
                rb.header("Content-Type", contentType).method(method, HttpRequest.BodyPublishers.ofString(body));
            } else {
                rb.method(method, HttpRequest.BodyPublishers.noBody());
            }
            HttpResponse<String> r = c.http().send(rb.build(), HttpResponse.BodyHandlers.ofString());
            last = new TwilioResponse(r.statusCode(), r.body(), flatten(r), System.currentTimeMillis() - started);
            if (!shouldRetry(method, last.status()) || attempt == attempts - 1) {
                return last;
            }
            long waitMs = backoffMs(attempt, last.header("retry-after"));
            logger.warn("Twilio returned HTTP {} for {} {}; retrying in {} ms ({}/{})", last.status(), method, uri.getPath(), waitMs, attempt + 1, c.maxRetries());
            Thread.sleep(waitMs);
        }
        return last;
    }

    /**
     * GET that follows pagination and gathers up to {@code limit} items from the array named
     * {@code arrayKey}. The result is a synthetic response whose body is
     * {@code {"<arrayKey>": [...], "count": n, "truncated": bool}}.
     */
    public static TwilioResponse getAll(TwilioConnection c, String product, String path, Params query, String arrayKey, int limit)
            throws IOException, InterruptedException {
        if (!query.asMap().containsKey("PageSize")) {
            query.add("PageSize", String.valueOf(Math.min(Math.max(limit, 1), 1000)));
        }
        JsonArray items = new JsonArray();
        URI next = uri(c, product, path, query);
        TwilioResponse resp = null;
        boolean truncated = false;
        long started = System.currentTimeMillis();
        for (int page = 0; page < MAX_PAGES && next != null; page++) {
            resp = execute(c, "GET", next, null, null);
            if (!resp.ok()) {
                return resp;
            }
            JsonObject o = resp.object();
            JsonElement arr = o == null ? null : o.get(arrayKey);
            if (arr != null && arr.isJsonArray()) {
                for (JsonElement el : arr.getAsJsonArray()) {
                    if (items.size() >= limit) {
                        truncated = true;
                        break;
                    }
                    items.add(el);
                }
            }
            if (items.size() >= limit) {
                truncated = truncated || hasNext(o);
                break;
            }
            next = nextUri(c, o);
        }
        JsonObject out = new JsonObject();
        out.add(arrayKey, items);
        out.addProperty("count", items.size());
        out.addProperty("truncated", truncated);
        return new TwilioResponse(resp == null ? 200 : resp.status(), out.toString(), null, System.currentTimeMillis() - started);
    }

    private static boolean hasNext(JsonObject o) {
        return o != null && (!Json.str(o, "next_page_uri").isEmpty()
                || (o.has("meta") && o.get("meta").isJsonObject() && !Json.str(o.getAsJsonObject("meta"), "next_page_url").isEmpty()));
    }

    private static URI nextUri(TwilioConnection c, JsonObject o) {
        if (o == null) {
            return null;
        }
        String rel = Json.str(o, "next_page_uri");
        if (!rel.isEmpty()) {
            return URI.create(c.baseUrl("api") + rel);
        }
        if (o.has("meta") && o.get("meta").isJsonObject()) {
            String abs = Json.str(o.getAsJsonObject("meta"), "next_page_url");
            if (!abs.isEmpty()) {
                URI u = URI.create(abs);
                return isTwilioHost(c, u) ? u : null; // never send credentials to a host Twilio did not name
            }
        }
        return null;
    }

    /** Downloads binary media (recordings). Follows redirects, sending credentials only to twilio.com. */
    public static byte[] download(TwilioConnection c, URI uri) throws IOException, InterruptedException {
        URI current = uri;
        for (int hop = 0; hop < 5; hop++) {
            HttpRequest.Builder rb = HttpRequest.newBuilder(current)
                    .timeout(Duration.ofSeconds(Math.max(c.timeoutSeconds(), 60)))
                    .header("User-Agent", USER_AGENT)
                    .GET();
            if (isTwilioHost(c, current)) {
                rb.header("Authorization", c.authHeader());
            }
            HttpResponse<byte[]> r = c.http().send(rb.build(), HttpResponse.BodyHandlers.ofByteArray());
            int s = r.statusCode();
            if (s >= 300 && s < 400) {
                String loc = r.headers().firstValue("location").orElse(null);
                if (loc == null) {
                    throw new IOException("Twilio redirected the download (HTTP " + s + ") without a Location header.");
                }
                current = current.resolve(loc);
                continue;
            }
            if (s < 200 || s >= 300) {
                throw new IOException("Download failed with HTTP " + s + " from " + current.getHost());
            }
            return r.body();
        }
        throw new IOException("Too many redirects while downloading media.");
    }

    private static void assertTwilioHost(TwilioConnection c, URI uri) {
        if (!isTwilioHost(c, uri)) {
            throw new IllegalArgumentException("Refusing to send Twilio credentials to non-Twilio host '" + uri.getHost() + "'.");
        }
    }

    private static boolean isTwilioHost(TwilioConnection c, URI uri) {
        String host = uri.getHost();
        if (host == null) {
            return false;
        }
        if (c.baseUrl("api").startsWith("http://")) { // test override against a local server
            return URI.create(c.baseUrl("api")).getHost().equalsIgnoreCase(host);
        }
        return host.equals("twilio.com") || host.endsWith(".twilio.com");
    }

    private static boolean shouldRetry(String method, int status) {
        if (status == 429) {
            return true;
        }
        boolean idempotent = "GET".equals(method) || "DELETE".equals(method);
        return idempotent && (status == 502 || status == 503 || status == 504);
    }

    static long backoffMs(int attempt, String retryAfter) {
        if (retryAfter != null) {
            try {
                return Math.min(Long.parseLong(retryAfter.trim()) * 1000L, 30_000L);
            } catch (NumberFormatException ignored) {
                // fall through to exponential backoff
            }
        }
        return Math.min(500L * (1L << attempt), 8_000L);
    }

    private static Map<String, String> flatten(HttpResponse<String> r) {
        Map<String, String> m = new HashMap<>();
        r.headers().map().forEach((k, v) -> {
            if (!v.isEmpty()) {
                m.put(k.toLowerCase(), v.get(0));
            }
        });
        return m;
    }
}
