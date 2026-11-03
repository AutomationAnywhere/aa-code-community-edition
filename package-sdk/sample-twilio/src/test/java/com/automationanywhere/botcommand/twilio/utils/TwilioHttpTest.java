package com.automationanywhere.botcommand.twilio.utils;

import com.automationanywhere.botcommand.twilio.FakeTwilio;
import com.automationanywhere.botcommand.twilio.FakeTwilio.Resp;
import com.google.gson.JsonObject;
import org.testng.annotations.Test;

import java.net.URI;
import java.util.Base64;

import static org.testng.Assert.*;

public class TwilioHttpTest {

    @Test
    public void postSendsBasicAuthFormBodyAndUserAgent() throws Exception {
        try (FakeTwilio t = new FakeTwilio()) {
            t.respondJson(201, "{\"sid\":\"SM1\"}");
            TwilioResponse r = TwilioHttp.post(t.connection(), "api", "/2010-04-01/Accounts/x/Messages.json",
                    new Params().add("To", "+15551234567").addRaw("Body", "a b"));
            assertEquals(r.status(), 201);
            FakeTwilio.Req q = t.last();
            assertEquals(q.method, "POST");
            assertEquals(q.body, "To=%2B15551234567&Body=a+b");
            assertEquals(q.headers.get("content-type"), "application/x-www-form-urlencoded");
            assertEquals(q.headers.get("authorization"),
                    "Basic " + Base64.getEncoder().encodeToString((FakeTwilio.ACCOUNT + ":secret-token").getBytes()));
            assertTrue(q.headers.get("user-agent").startsWith("aa-twilio-package/"));
        }
    }

    @Test
    public void retriesOn429HonoringRetryAfter() throws Exception {
        try (FakeTwilio t = new FakeTwilio()) {
            t.respond(req -> t.requests.size() < 3
                    ? Resp.json(429, "{\"code\":20429,\"message\":\"Too many requests\"}").header("Retry-After", "0")
                    : Resp.json(201, "{\"sid\":\"SM1\"}"));
            TwilioResponse r = TwilioHttp.post(t.connection(), "api", "/x", new Params().add("a", "b"));
            assertEquals(r.status(), 201);
            assertEquals(t.requests.size(), 3);
        }
    }

    @Test
    public void givesUpAfterMaxRetriesAndReturnsTheError() throws Exception {
        try (FakeTwilio t = new FakeTwilio()) {
            t.respond(req -> Resp.json(429, "{\"code\":20429}").header("Retry-After", "0"));
            TwilioResponse r = TwilioHttp.get(t.connection(), "api", "/x", null);
            assertEquals(r.status(), 429);
            assertEquals(t.requests.size(), 3, "1 try + 2 retries");
        }
    }

    /** A POST may already have sent the SMS / placed the call, so a server error must not repeat it. */
    @Test
    public void postIsNeverRetriedOnServerError() throws Exception {
        try (FakeTwilio t = new FakeTwilio()) {
            t.respondJson(503, "{}");
            TwilioResponse r = TwilioHttp.post(t.connection(), "api", "/x", new Params().add("a", "b"));
            assertEquals(r.status(), 503);
            assertEquals(t.requests.size(), 1);
        }
    }

    @Test
    public void getIsRetriedOnServerError() throws Exception {
        try (FakeTwilio t = new FakeTwilio()) {
            t.respond(req -> t.requests.size() < 2 ? Resp.json(503, "{}") : Resp.json(200, "{\"ok\":true}"));
            TwilioResponse r = TwilioHttp.get(t.connection(), "api", "/x", null);
            assertEquals(r.status(), 200);
            assertEquals(t.requests.size(), 2);
        }
    }

    @Test
    public void getAllFollowsV2010PaginationUpToLimit() throws Exception {
        try (FakeTwilio t = new FakeTwilio()) {
            t.respond(req -> req.query.contains("Page=1")
                    ? Resp.json(200, "{\"messages\":[{\"sid\":\"SM3\"},{\"sid\":\"SM4\"}],\"next_page_uri\":null}")
                    : Resp.json(200, "{\"messages\":[{\"sid\":\"SM1\"},{\"sid\":\"SM2\"}],\"next_page_uri\":\"/2010-04-01/Accounts/x/Messages.json?PageSize=2&Page=1\"}"));
            TwilioResponse r = TwilioHttp.getAll(t.connection(), "api", "/2010-04-01/Accounts/x/Messages.json", new Params(), "messages", 3);
            JsonObject o = r.object();
            assertEquals(o.get("count").getAsInt(), 3);
            assertTrue(o.get("truncated").getAsBoolean());
            assertEquals(o.getAsJsonArray("messages").get(2).getAsJsonObject().get("sid").getAsString(), "SM3");
            assertEquals(t.requests.size(), 2);
            assertTrue(t.requests.get(0).query.contains("PageSize=3"), t.requests.get(0).query);
        }
    }

    @Test
    public void getAllStopsWhenNoMorePagesAndIsNotTruncated() throws Exception {
        try (FakeTwilio t = new FakeTwilio()) {
            t.respondJson(200, "{\"messages\":[{\"sid\":\"SM1\"}],\"next_page_uri\":null}");
            JsonObject o = TwilioHttp.getAll(t.connection(), "api", "/m", new Params(), "messages", 50).object();
            assertEquals(o.get("count").getAsInt(), 1);
            assertFalse(o.get("truncated").getAsBoolean());
        }
    }

    @Test
    public void getAllFollowsV2MetaNextPageUrl() throws Exception {
        try (FakeTwilio t = new FakeTwilio()) {
            t.respond(req -> req.query.contains("PageToken")
                    ? Resp.json(200, "{\"transcripts\":[{\"sid\":\"GT2\"}],\"meta\":{\"next_page_url\":null}}")
                    : Resp.json(200, "{\"transcripts\":[{\"sid\":\"GT1\"}],\"meta\":{\"next_page_url\":\"" + t.baseUrl() + "/v2/Transcripts?PageToken=abc\"}}"));
            JsonObject o = TwilioHttp.getAll(t.connection(), "intelligence", "/v2/Transcripts", new Params(), "transcripts", 10).object();
            assertEquals(o.get("count").getAsInt(), 2);
        }
    }

    /** Credentials must never be sent to a host Twilio did not name, even via a pagination link. */
    @Test
    public void getAllIgnoresNextPageLinksToOtherHosts() throws Exception {
        try (FakeTwilio t = new FakeTwilio()) {
            t.respondJson(200, "{\"transcripts\":[{\"sid\":\"GT1\"}],\"meta\":{\"next_page_url\":\"http://localhost:" + t.port() + "/steal\"}}");
            JsonObject o = TwilioHttp.getAll(t.connection(), "intelligence", "/v2/Transcripts", new Params(), "transcripts", 10).object();
            assertEquals(o.get("count").getAsInt(), 1);
            assertEquals(t.requests.size(), 1, "the foreign link must not be requested");
        }
    }

    @Test
    public void refusesToSendCredentialsToNonTwilioHosts() {
        TwilioConnection real = new TwilioConnection(FakeTwilio.ACCOUNT, FakeTwilio.ACCOUNT, "tok", "", "", 5, 0, true, null);
        assertThrows(IllegalArgumentException.class,
                () -> TwilioHttp.execute(real, "GET", URI.create("https://api.twilio.com.evil.example/x"), null, null));
        assertThrows(IllegalArgumentException.class,
                () -> TwilioHttp.execute(real, "GET", URI.create("http://127.0.0.1:1/x"), null, null));
    }

    @Test
    public void pathMustBeRelative() {
        TwilioConnection c = new TwilioConnection(FakeTwilio.ACCOUNT, FakeTwilio.ACCOUNT, "tok", "", "", 5, 0, true, null);
        assertThrows(IllegalArgumentException.class, () -> TwilioHttp.uri(c, "api", "https://evil.example/x", null));
        assertThrows(IllegalArgumentException.class, () -> TwilioHttp.uri(c, "api", "/a@evil.example", null));
        assertEquals(TwilioHttp.uri(c, "verify", "/v2/Services", null).toString(), "https://verify.twilio.com/v2/Services");
    }

    @Test
    public void regionalHostsNeedBothEdgeAndRegion() {
        TwilioConnection regional = new TwilioConnection(FakeTwilio.ACCOUNT, "SK" + "a".repeat(32), "s", "au1", "sydney", 5, 0, true, null);
        assertEquals(regional.baseUrl("api"), "https://api.sydney.au1.twilio.com");
        TwilioConnection half = new TwilioConnection(FakeTwilio.ACCOUNT, FakeTwilio.ACCOUNT, "s", "au1", "", 5, 0, true, null);
        assertEquals(half.baseUrl("api"), "https://api.twilio.com");
    }

    @Test
    public void downloadFollowsRedirectsButDropsCredentialsOffTwilio() throws Exception {
        try (FakeTwilio t = new FakeTwilio(); FakeTwilio storage = new FakeTwilio()) {
            storage.respond(req -> Resp.json(200, "AUDIO"));
            // Redirect to "localhost" (a different host name than the 127.0.0.1 Twilio stand-in)
            t.respond(req -> Resp.json(302, "").header("Location", "http://localhost:" + storage.port() + "/rec.mp3"));
            byte[] data = TwilioHttp.download(t.connection(), URI.create(t.baseUrl() + "/Recordings/RE1.mp3"));
            assertEquals(new String(data), "AUDIO");
            assertNotNull(t.last().headers.get("authorization"), "Twilio host receives credentials");
            assertNull(storage.last().headers.get("authorization"), "storage host must not");
        }
    }

    @Test
    public void closedConnectionRefusesToSend() throws Exception {
        try (FakeTwilio t = new FakeTwilio()) {
            TwilioConnection c = t.connection();
            c.close();
            assertThrows(IllegalStateException.class, () -> TwilioHttp.get(c, "api", "/x", null));
        }
    }
}
