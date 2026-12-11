package com.automationanywhere.botcommand.__pkg__;

import com.automationanywhere.botcommand.data.impl.DictionaryValue;
import com.automationanywhere.botcommand.exception.BotCommandException;
import com.automationanywhere.core.security.SecureString;
import com.sun.net.httpserver.HttpServer;
import org.testng.annotations.Test;

import java.net.InetSocketAddress;
import java.nio.charset.StandardCharsets;
import java.util.HashMap;
import java.util.Map;
import java.util.concurrent.atomic.AtomicReference;

import static org.testng.Assert.*;

/** Drives the real @Execute methods against a local HTTP server (no mocks of the HTTP layer, no live calls). */
public class ActionsTest {

    private static <T> T withSessions(T action, Map<String, Object> sessions) throws Exception {
        action.getClass().getMethod("setSessions", Map.class).invoke(action, sessions);
        return action;
    }

    @Test
    public void getItemsParsesTheJsonIntoADictionary() throws Exception {
        AtomicReference<String> auth = new AtomicReference<>();
        HttpServer server = HttpServer.create(new InetSocketAddress("127.0.0.1", 0), 0);
        server.createContext("/v1/items", ex -> {
            auth.set(ex.getRequestHeaders().getFirst("Authorization"));
            byte[] b = "[{\"id\":\"7\",\"name\":\"Ada\"},{\"id\":\"8\",\"name\":\"Grace\"}]".getBytes(StandardCharsets.UTF_8);
            ex.sendResponseHeaders(200, b.length);
            ex.getResponseBody().write(b);
            ex.close();
        });
        server.start();
        try {
            Map<String, Object> sessions = new HashMap<>();
            withSessions(new Connect(), sessions).execute("Default", "http://127.0.0.1:" + server.getAddress().getPort(),
                    new SecureString("s3cret".toCharArray()), null);
            DictionaryValue d = withSessions(new GetItems(), sessions).execute("Default", "/v1/items");
            assertEquals(d.get("status").toString(), "success");
            assertEquals(d.get("count").toString(), "2");
            assertEquals(d.get("7").toString(), "Ada");
            assertEquals(d.get("8").toString(), "Grace");
            assertEquals(auth.get(), "Bearer s3cret");
            assertTrue(withSessions(new Disconnect(), sessions).execute("Default").toString().contains("closed"));
        } finally {
            server.stop(0);
        }
    }

    @Test
    public void getItemsWithoutConnectGivesAnActionableError() throws Exception {
        try {
            withSessions(new GetItems(), new HashMap<>()).execute("Default", "/v1/items");
            fail("expected an error");
        } catch (BotCommandException e) {
            assertTrue(e.getMessage().contains("Connect"));
        }
    }
}
