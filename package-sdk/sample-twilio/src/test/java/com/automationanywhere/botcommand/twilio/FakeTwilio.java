package com.automationanywhere.botcommand.twilio;

import com.automationanywhere.botcommand.data.impl.DictionaryValue;
import com.automationanywhere.botcommand.twilio.utils.TwilioConnection;
import com.sun.net.httpserver.HttpServer;

import java.io.IOException;
import java.net.InetSocketAddress;
import java.nio.charset.StandardCharsets;
import java.util.HashMap;
import java.util.List;
import java.util.Map;
import java.util.concurrent.CopyOnWriteArrayList;
import java.util.function.Function;

/**
 * A real HTTP server on localhost standing in for api.twilio.com. Tests drive the actual
 * {@code @Execute} methods against it, so request building, auth, retries and parsing are exercised
 * end to end without mocking the HTTP layer.
 */
public final class FakeTwilio implements AutoCloseable {

    public static final String ACCOUNT = "AC" + "a".repeat(32);

    public static final class Req {
        public String method, path, query, body;
        public Map<String, String> headers = new HashMap<>();
    }

    public static final class Resp {
        public int status;
        public String body;
        public Map<String, String> headers = new HashMap<>();

        public static Resp json(int status, String body) {
            Resp r = new Resp();
            r.status = status;
            r.body = body;
            return r;
        }

        public Resp header(String k, String v) {
            headers.put(k, v);
            return this;
        }
    }

    public final List<Req> requests = new CopyOnWriteArrayList<>();
    private final HttpServer server;
    private volatile Function<Req, Resp> handler = r -> Resp.json(404, "{}");

    public FakeTwilio() throws IOException {
        server = HttpServer.create(new InetSocketAddress("127.0.0.1", 0), 0);
        server.createContext("/", ex -> {
            Req req = new Req();
            req.method = ex.getRequestMethod();
            req.path = ex.getRequestURI().getRawPath();
            req.query = ex.getRequestURI().getRawQuery() == null ? "" : ex.getRequestURI().getRawQuery();
            req.body = new String(ex.getRequestBody().readAllBytes(), StandardCharsets.UTF_8);
            ex.getRequestHeaders().forEach((k, v) -> req.headers.put(k.toLowerCase(), v.get(0)));
            requests.add(req);
            Resp resp = handler.apply(req);
            byte[] out = resp.body == null ? new byte[0] : resp.body.getBytes(StandardCharsets.UTF_8);
            resp.headers.forEach((k, v) -> ex.getResponseHeaders().add(k, v));
            ex.getResponseHeaders().add("Content-Type", "application/json");
            ex.sendResponseHeaders(resp.status, out.length == 0 ? -1 : out.length);
            if (out.length > 0) {
                ex.getResponseBody().write(out);
            }
            ex.close();
        });
        server.start();
    }

    public FakeTwilio respond(Function<Req, Resp> h) {
        this.handler = h;
        return this;
    }

    public FakeTwilio respondJson(int status, String body) {
        return respond(r -> Resp.json(status, body));
    }

    public int port() { return server.getAddress().getPort(); }
    public String baseUrl() { return "http://127.0.0.1:" + port(); }

    public Req last() { return requests.get(requests.size() - 1); }

    public TwilioConnection connection() {
        return connection(true);
    }

    public TwilioConnection connection(boolean raiseOnError) {
        return new TwilioConnection(ACCOUNT, ACCOUNT, "secret-token", "", "", 5, 2, raiseOnError, baseUrl());
    }

    public Map<String, Object> sessions(boolean raiseOnError) {
        Map<String, Object> m = new HashMap<>();
        m.put("Default", connection(raiseOnError));
        return m;
    }

    public Map<String, Object> sessions() {
        return sessions(true);
    }

    @Override
    public void close() {
        server.stop(0);
    }

    // ---- helpers for assertions -------------------------------------------------------------

    public static String sid(String prefix) {
        return prefix + "b".repeat(32);
    }

    @SuppressWarnings("rawtypes")
    public static String field(DictionaryValue d, String key) {
        com.automationanywhere.botcommand.data.Value v = d.get().get(key);
        return v == null ? null : String.valueOf(v.get());
    }
}
