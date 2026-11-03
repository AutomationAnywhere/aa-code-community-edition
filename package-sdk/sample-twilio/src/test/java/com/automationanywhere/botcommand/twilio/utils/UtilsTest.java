package com.automationanywhere.botcommand.twilio.utils;

import org.testng.annotations.Test;

import java.util.Arrays;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

import static org.testng.Assert.*;

public class UtilsTest {

    // ---- Params ---------------------------------------------------------------------------

    @Test
    public void paramsSkipBlanksAndEncode() {
        String enc = new Params().add("To", "+15551234567").add("Body", "  ").add("From", (String) null)
                .addRaw("Body", "hi & bye").add("DateSent>", "2026-10-01").encode();
        assertEquals(enc, "To=%2B15551234567&Body=hi+%26+bye&DateSent%3E=2026-10-01");
    }

    @Test
    public void paramsRepeatLinesAndKeepEmptyWhenAsked() {
        Params p = new Params().addLines("MediaUrl", "https://a/1.png\n\n https://a/2.png \r\n").addAlways("Body", "");
        assertEquals(p.encode(), "MediaUrl=https%3A%2F%2Fa%2F1.png&MediaUrl=https%3A%2F%2Fa%2F2.png&Body=");
    }

    @Test
    public void paramsNumbersAreIntegers() {
        assertEquals(new Params().add("Timeout", 60.0).add("Record", true).encode(), "Timeout=60&Record=true");
    }

    // ---- Validate -------------------------------------------------------------------------

    @Test
    public void sidAcceptsRightPrefixAndRejectsOthers() {
        String ok = "SM" + "0123456789abcdef".repeat(2);
        assertEquals(Validate.sid("Message SID", ok, "SM", "MM"), ok);
        assertThrows(IllegalArgumentException.class, () -> Validate.sid("Message SID", "CA" + "a".repeat(32), "SM", "MM"));
        assertThrows(IllegalArgumentException.class, () -> Validate.sid("Message SID", "SM123", "SM"));
        assertThrows(IllegalArgumentException.class, () -> Validate.sid("Message SID", "", "SM"));
    }

    /** Regression guard: identifiers go into URL paths, so traversal and host tricks must fail. */
    @Test
    public void sidRejectsPathInjection() {
        for (String bad : Arrays.asList("../../Accounts", "SM" + "a".repeat(32) + "/../x", "SM" + "a".repeat(30) + "/?", "evil.com/SM")) {
            assertThrows(bad, IllegalArgumentException.class, () -> Validate.sid("SID", bad, "SM"));
        }
    }

    @Test
    public void productAndSegmentGuards() {
        assertEquals(Validate.product("Verify"), "verify");
        assertThrows(IllegalArgumentException.class, () -> Validate.product("api.evil.com/x"));
        assertThrows(IllegalArgumentException.class, () -> Validate.product("a@b"));
        assertThrows(IllegalArgumentException.class, () -> Validate.segment("Country", "US/../x"));
        assertEquals(Validate.limit(null, 50, 100), 50);
        assertEquals(Validate.limit(500.0, 50, 100), 100);
        assertEquals(Validate.limit(-3.0, 50, 100), 50);
    }

    // ---- TwiML ----------------------------------------------------------------------------

    @Test
    public void conversationRelayTwiml() {
        Map<String, String> attrs = new LinkedHashMap<>();
        attrs.put("url", "wss://agent.example.com/relay");
        attrs.put("welcomeGreeting", "Hi, it's \"TeslaScout\" & co");
        attrs.put("language", "en-US");
        attrs.put("hints", "");
        attrs.put("dtmfDetection", "true");
        Map<String, String> params = new LinkedHashMap<>();
        params.put("session", "abc<1>");
        String x = TwimlBuilder.conversationRelay("https://x/done", attrs, params);
        assertEquals(x, "<?xml version=\"1.0\" encoding=\"UTF-8\"?><Response><Connect action=\"https://x/done\">"
                + "<ConversationRelay url=\"wss://agent.example.com/relay\" welcomeGreeting=\"Hi, it&apos;s &quot;TeslaScout&quot; &amp; co\" language=\"en-US\" dtmfDetection=\"true\">"
                + "<Parameter name=\"session\" value=\"abc&lt;1&gt;\"/></ConversationRelay></Connect></Response>");
    }

    @Test
    public void conversationRelayRequiresSecureWebSocket() {
        Map<String, String> attrs = new LinkedHashMap<>();
        attrs.put("url", "https://agent.example.com/relay");
        assertThrows(IllegalArgumentException.class, () -> TwimlBuilder.conversationRelay(null, attrs, null));
        attrs.put("url", "ws://agent.example.com/relay");
        assertThrows(IllegalArgumentException.class, () -> TwimlBuilder.conversationRelay(null, attrs, null));
    }

    @Test
    public void sayTwimlEscapesAndHangs() {
        assertEquals(TwimlBuilder.say("5 < 6 & done", "Polly.Joanna-Neural", null, 2, true),
                "<?xml version=\"1.0\" encoding=\"UTF-8\"?><Response><Pause length=\"2\"/><Say voice=\"Polly.Joanna-Neural\">5 &lt; 6 &amp; done</Say><Hangup/></Response>");
        assertThrows(IllegalArgumentException.class, () -> TwimlBuilder.say(" ", null, null, 0, false));
    }

    // ---- Signature validation -------------------------------------------------------------

    private static Map<String, List<String>> docParams() {
        Map<String, List<String>> p = new LinkedHashMap<>();
        p.put("Digits", List.of("1234"));
        p.put("To", List.of("+18005551212"));
        p.put("From", List.of("+14158675310"));
        p.put("Caller", List.of("+14158675310"));
        p.put("CallSid", List.of("CA1234567890ABCDE"));
        return p;
    }

    /** Worked example from Twilio's "Webhooks security" documentation. */
    @Test
    public void signatureMatchesTwilioDocumentationVector() {
        String url = "https://example.com/myapp.php?foo=1&bar=2";
        assertEquals(SignatureValidator.sign("12345", url, docParams()), "L/OH5YylLD5NRKLltdqwSvS0BnU=");
        assertTrue(SignatureValidator.validate("12345", url, docParams(), "L/OH5YylLD5NRKLltdqwSvS0BnU="));
    }

    @Test
    public void signatureRejectsTamperingAndWrongToken() {
        String url = "https://example.com/myapp.php?foo=1&bar=2";
        String sig = "L/OH5YylLD5NRKLltdqwSvS0BnU=";
        Map<String, List<String>> tampered = docParams();
        tampered.put("Digits", List.of("9999"));
        assertFalse(SignatureValidator.validate("12345", url, tampered, sig));
        assertFalse(SignatureValidator.validate("wrong", url, docParams(), sig));
        assertFalse(SignatureValidator.validate("12345", url, docParams(), ""));
        assertFalse(SignatureValidator.validate("12345", url, docParams(), null));
    }

    @Test
    public void signatureToleratesDefaultPortDifferences() {
        String sig = SignatureValidator.sign("12345", "https://example.com/hook", docParams());
        assertTrue(SignatureValidator.validate("12345", "https://example.com:443/hook", docParams(), sig));
        String sigPort = SignatureValidator.sign("12345", "https://example.com:443/hook", docParams());
        assertTrue(SignatureValidator.validate("12345", "https://example.com/hook", docParams(), sigPort));
        assertFalse(SignatureValidator.validate("12345", "https://example.com:8443/hook", docParams(), sig));
    }

    /** Worked JSON-body example from the same documentation page (token not published, so we sign with our own). */
    @Test
    public void jsonBodySignatureChecksHashAndSignature() {
        String body = "{\"CallSid\":\"CA1234567890ABCDE\",\"Caller\":\"+12349013030\"}";
        String url = "https://example.com/myapp?bodySHA256=5ccde7145dfb8f56479710896586cb9d5911809d83afbe34627818790db0aec9";
        String sig = SignatureValidator.sign("tok", url, null);
        assertTrue(SignatureValidator.validateJsonBody("tok", url, body, sig));
        assertFalse(SignatureValidator.validateJsonBody("tok", url, body + " ", sig), "body changed after signing");
        assertFalse(SignatureValidator.validateJsonBody("tok", "https://example.com/myapp", body, sig), "no bodySHA256 in URL");
    }

    // ---- Misc -----------------------------------------------------------------------------

    @Test
    public void backoffHonorsRetryAfterAndCaps() {
        assertEquals(TwilioHttp.backoffMs(0, null), 500L);
        assertEquals(TwilioHttp.backoffMs(2, null), 2000L);
        assertEquals(TwilioHttp.backoffMs(9, null), 8000L);
        assertEquals(TwilioHttp.backoffMs(0, "3"), 3000L);
        assertEquals(TwilioHttp.backoffMs(0, "9999"), 30000L);
        assertEquals(TwilioHttp.backoffMs(1, "soon"), 1000L);
    }

    @Test
    public void resultPrefixesReservedKeysSoEnvelopeIsNeverOverwritten() {
        TwilioResponse r = new TwilioResponse(201, "{\"sid\":\"SM1\",\"status\":\"queued\",\"error_code\":null}", null, 5);
        Map<String, String> f = Result.of(r).pick("sid", "status", "error_code").fields();
        assertEquals(f.get("sid"), "SM1");
        assertEquals(f.get("twilio_status"), "queued");
        assertEquals(f.get("twilio_error_code"), "");
        assertFalse(f.containsKey("status"));
    }
}
