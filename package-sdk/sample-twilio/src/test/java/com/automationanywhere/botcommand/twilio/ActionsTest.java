package com.automationanywhere.botcommand.twilio;

import com.automationanywhere.botcommand.data.Value;
import com.automationanywhere.botcommand.data.impl.BooleanValue;
import com.automationanywhere.botcommand.data.impl.DictionaryValue;
import com.automationanywhere.botcommand.data.impl.StringValue;
import com.automationanywhere.botcommand.exception.BotCommandException;
import com.automationanywhere.botcommand.twilio.FakeTwilio.Resp;
import com.automationanywhere.core.security.SecureString;
import org.testng.annotations.Test;

import java.nio.file.Files;
import java.nio.file.Path;
import java.util.LinkedHashMap;
import java.util.Map;

import static com.automationanywhere.botcommand.twilio.FakeTwilio.field;
import static com.automationanywhere.botcommand.twilio.FakeTwilio.sid;
import static org.testng.Assert.*;

/** Drives the real @Execute methods against a local HTTP server standing in for Twilio. */
public class ActionsTest {

    private static final String DEF = "Default";

    private static <T> T withSessions(T action, Map<String, Object> sessions) throws Exception {
        action.getClass().getMethod("setSessions", Map.class).invoke(action, sessions);
        return action;
    }

    // ---- Messaging ------------------------------------------------------------------------

    @Test
    public void sendMessageBuildsTheFormAndExposesFields() throws Exception {
        try (FakeTwilio t = new FakeTwilio()) {
            t.respondJson(201, "{\"sid\":\"" + sid("SM") + "\",\"status\":\"queued\",\"to\":\"+15551234567\",\"num_segments\":\"1\",\"error_code\":null}");
            DictionaryValue d = withSessions(new SendMessage(), t.sessions()).execute(DEF, "+15551234567", "+15557654321", null,
                    "Hello & welcome", "https://a/1.png\nhttps://a/2.png", null, null, "https://cb", null);
            assertEquals(field(d, "status"), "success");
            assertEquals(field(d, "http_status"), "201");
            assertEquals(field(d, "sid"), sid("SM"));
            assertEquals(field(d, "twilio_status"), "queued");
            assertEquals(field(d, "error_code"), "", "envelope error_code stays empty on success");
            FakeTwilio.Req q = t.last();
            assertEquals(q.path, "/2010-04-01/Accounts/" + FakeTwilio.ACCOUNT + "/Messages.json");
            assertEquals(q.body, "To=%2B15551234567&From=%2B15557654321&Body=Hello+%26+welcome"
                    + "&MediaUrl=https%3A%2F%2Fa%2F1.png&MediaUrl=https%3A%2F%2Fa%2F2.png&StatusCallback=https%3A%2F%2Fcb");
        }
    }

    @Test
    public void sendMessageValidatesBeforeCallingTwilio() throws Exception {
        try (FakeTwilio t = new FakeTwilio()) {
            SendMessage a = withSessions(new SendMessage(), t.sessions());
            expectError(() -> a.execute(DEF, "+1555", null, null, "hi", null, null, null, null, null), "From");
            expectError(() -> a.execute(DEF, "+1555", "+1556", null, null, null, null, null, null, null), "Body");
            expectError(() -> a.execute(DEF, "+1555", "+1556", null, "hi", null, null, null, null, "2026-10-12T15:00:00Z"), "Messaging Service");
            expectError(() -> a.execute(DEF, "+1555", "+1556", null, "hi", null, "HX123", null, null, null), "Content template SID");
            expectError(() -> a.execute(DEF, "+1555", "+1556", null, "hi", null, null, "{not json", null, null), "valid JSON");
            assertEquals(t.requests.size(), 0, "nothing should reach Twilio");
        }
    }

    @Test
    public void sendMessageSchedulesThroughAMessagingService() throws Exception {
        try (FakeTwilio t = new FakeTwilio()) {
            t.respondJson(201, "{\"sid\":\"" + sid("SM") + "\",\"status\":\"scheduled\"}");
            withSessions(new SendMessage(), t.sessions()).execute(DEF, "+1555", null, sid("MG"), "later", null, null, null, null, "2026-10-12T15:00:00Z");
            assertTrue(t.last().body.contains("MessagingServiceSid=" + sid("MG")));
            assertTrue(t.last().body.contains("ScheduleType=fixed&SendAt=2026-10-12T15%3A00%3A00Z"), t.last().body);
        }
    }

    @Test
    public void twilioErrorRaisesWithCodeAndMoreInfo() throws Exception {
        try (FakeTwilio t = new FakeTwilio()) {
            t.respondJson(400, "{\"code\":21211,\"message\":\"The 'To' number is not a valid phone number.\",\"more_info\":\"https://www.twilio.com/docs/errors/21211\",\"status\":400}");
            SendMessage a = withSessions(new SendMessage(), t.sessions(true));
            BotCommandException e = expectThrows(BotCommandException.class,
                    () -> a.execute(DEF, "nope", "+1556", null, "hi", null, null, null, null, null));
            assertTrue(e.getMessage().contains("21211"), e.getMessage());
            assertTrue(e.getMessage().contains("not a valid phone number"), e.getMessage());
            assertTrue(e.getMessage().contains("docs/errors/21211"), e.getMessage());
        }
    }

    @Test
    public void twilioErrorCanBeReturnedInsteadOfRaised() throws Exception {
        try (FakeTwilio t = new FakeTwilio()) {
            t.respondJson(400, "{\"code\":21211,\"message\":\"Bad number\",\"more_info\":\"https://m\"}");
            DictionaryValue d = withSessions(new SendMessage(), t.sessions(false)).execute(DEF, "nope", "+1556", null, "hi", null, null, null, null, null);
            assertEquals(field(d, "status"), "error");
            assertEquals(field(d, "http_status"), "400");
            assertEquals(field(d, "error_code"), "21211");
            assertTrue(field(d, "error_message").contains("Bad number"));
            assertEquals(field(d, "error_more_info"), "https://m");
        }
    }

    @Test
    public void unauthorizedGivesCredentialAdvice() throws Exception {
        try (FakeTwilio t = new FakeTwilio()) {
            t.respondJson(401, "{\"code\":20003,\"message\":\"Authenticate\"}");
            GetMessage a = withSessions(new GetMessage(), t.sessions());
            BotCommandException e = expectThrows(BotCommandException.class, () -> a.execute(DEF, sid("SM")));
            assertTrue(e.getMessage().contains("Account SID and Auth Token"), e.getMessage());
        }
    }

    @Test
    public void missingSessionExplainsHowToFix() {
        GetMessage a = new GetMessage();
        a.setSessions(new java.util.HashMap<>());
        BotCommandException e = expectThrows(BotCommandException.class, () -> a.execute("Nope", sid("SM")));
        assertTrue(e.getMessage().contains("Connect"), e.getMessage());
        assertTrue(e.getMessage().contains("'Nope'"), e.getMessage());
    }

    @Test
    public void sidsCannotInjectPathSegments() throws Exception {
        try (FakeTwilio t = new FakeTwilio()) {
            GetMessage a = withSessions(new GetMessage(), t.sessions());
            expectError(() -> a.execute(DEF, "../../Accounts/ACxxxx"), "Message SID");
            assertEquals(t.requests.size(), 0);
        }
    }

    @Test
    public void listMessagesPaginatesAndFiltersByDate() throws Exception {
        try (FakeTwilio t = new FakeTwilio()) {
            t.respondJson(200, "{\"messages\":[{\"sid\":\"SM1\"},{\"sid\":\"SM2\"}],\"next_page_uri\":null}");
            DictionaryValue d = withSessions(new ListMessages(), t.sessions()).execute(DEF, "+1555", null, "2026-10-01", "2026-10-31", 10.0);
            assertEquals(field(d, "count"), "2");
            assertEquals(field(d, "truncated"), "false");
            assertTrue(field(d, "items").startsWith("[{\"sid\":\"SM1\""));
            assertTrue(t.last().query.contains("To=%2B1555"), t.last().query);
            assertTrue(t.last().query.contains("DateSent%3E=2026-10-01"), t.last().query);
            assertTrue(t.last().query.contains("DateSent%3C=2026-10-31"), t.last().query);
        }
    }

    @Test
    public void updateMessageRedactsWithAnEmptyBody() throws Exception {
        try (FakeTwilio t = new FakeTwilio()) {
            t.respondJson(200, "{\"sid\":\"" + sid("SM") + "\",\"status\":\"delivered\",\"body\":\"\"}");
            withSessions(new UpdateMessage(), t.sessions()).execute(DEF, sid("SM"), "redact");
            assertEquals(t.last().body, "Body=");
            withSessions(new UpdateMessage(), t.sessions()).execute(DEF, sid("SM"), "cancel");
            assertEquals(t.last().body, "Status=canceled");
        }
    }

    @Test
    public void destructiveActionsNeedConfirmation() throws Exception {
        try (FakeTwilio t = new FakeTwilio()) {
            t.respondJson(204, null);
            DeleteMessage del = withSessions(new DeleteMessage(), t.sessions());
            expectError(() -> del.execute(DEF, sid("SM"), false), "Confirm");
            expectError(() -> del.execute(DEF, sid("SM"), null), "Confirm");
            assertEquals(t.requests.size(), 0);
            DictionaryValue d = del.execute(DEF, sid("SM"), true);
            assertEquals(field(d, "deleted"), "true");
            assertEquals(t.last().method, "DELETE");

            expectError(() -> withSessions(new DeleteRecording(), t.sessions()).execute(DEF, sid("RE"), false), "Confirm");
            expectError(() -> withSessions(new ReleasePhoneNumber(), t.sessions()).execute(DEF, sid("PN"), false), "Confirm");
            expectError(() -> withSessions(new BuyPhoneNumber(), t.sessions()).execute(DEF, "+15551234567", null, null, null, null, false), "Confirm");
            assertEquals(t.requests.size(), 1);
        }
    }

    // ---- Voice ----------------------------------------------------------------------------

    @Test
    public void makeCallNeedsExactlyOneOfUrlOrTwiml() throws Exception {
        try (FakeTwilio t = new FakeTwilio()) {
            MakeCall a = withSessions(new MakeCall(), t.sessions());
            expectError(() -> a.execute(DEF, "+1555", "+1556", null, null, null, null, false, "mono", "None", 60.0, null, null), "exactly one");
            expectError(() -> a.execute(DEF, "+1555", "+1556", "https://u", "<Response/>", null, null, false, "mono", "None", 60.0, null, null), "exactly one");
        }
    }

    @Test
    public void makeCallSendsInlineTwimlAndOptions() throws Exception {
        try (FakeTwilio t = new FakeTwilio()) {
            t.respondJson(201, "{\"sid\":\"" + sid("CA") + "\",\"status\":\"queued\"}");
            DictionaryValue d = withSessions(new MakeCall(), t.sessions()).execute(DEF, "+1555", "+1556", null, "<Response><Say>Hi</Say></Response>",
                    "https://cb", "initiated  completed", true, "dual", "Enable", 45.0, 600.0, "ww1");
            assertEquals(field(d, "sid"), sid("CA"));
            String b = t.last().body;
            assertTrue(b.contains("Twiml=%3CResponse%3E%3CSay%3EHi%3C%2FSay%3E%3C%2FResponse%3E"), b);
            assertTrue(b.contains("StatusCallbackEvent=initiated&StatusCallbackEvent=completed"), b);
            assertTrue(b.contains("Record=true&RecordingChannels=dual"), b);
            assertTrue(b.contains("MachineDetection=Enable"), b);
            assertTrue(b.contains("Timeout=45") && b.contains("TimeLimit=600") && b.contains("SendDigits=ww1"), b);
            assertFalse(b.contains("Url="), b);
        }
    }

    @Test
    public void updateCallOperationsMapToTwilioParameters() throws Exception {
        try (FakeTwilio t = new FakeTwilio()) {
            t.respondJson(200, "{\"sid\":\"" + sid("CA") + "\",\"status\":\"completed\"}");
            UpdateCall a = withSessions(new UpdateCall(), t.sessions());
            a.execute(DEF, sid("CA"), "end", null);
            assertEquals(t.last().body, "Status=completed");
            a.execute(DEF, sid("CA"), "redirect", "https://x/next");
            assertEquals(t.last().body, "Url=https%3A%2F%2Fx%2Fnext");
            expectError(() -> a.execute(DEF, sid("CA"), "redirect", ""), "URL or TwiML");
        }
    }

    @Test
    public void downloadRecordingWritesTheAudioAndRejectsPathsInFileName() throws Exception {
        try (FakeTwilio t = new FakeTwilio()) {
            t.respond(r -> Resp.json(200, "ID3-fake-audio"));
            Path dir = Files.createTempDirectory("twilio-rec");
            DownloadRecording a = withSessions(new DownloadRecording(), t.sessions());
            DictionaryValue d = a.execute(DEF, sid("RE"), "mp3", dir.toString(), null);
            Path file = dir.resolve(sid("RE") + ".mp3");
            assertEquals(Files.readString(file), "ID3-fake-audio");
            assertEquals(field(d, "path"), file.toString());
            assertEquals(field(d, "bytes"), "14");
            assertEquals(t.last().path, "/2010-04-01/Accounts/" + FakeTwilio.ACCOUNT + "/Recordings/" + sid("RE") + ".mp3");
            expectError(() -> a.execute(DEF, sid("RE"), "mp3", dir.toString(), "../escape.mp3"), "folder path");
        }
    }

    // ---- Verify / Lookup ------------------------------------------------------------------

    @Test
    public void checkVerificationReportsApprovedOnlyForValidApproved() throws Exception {
        try (FakeTwilio t = new FakeTwilio()) {
            CheckVerification a = withSessions(new CheckVerification(), t.sessions());
            t.respondJson(200, "{\"sid\":\"VE1\",\"status\":\"approved\",\"valid\":true}");
            assertEquals(field(a.execute(DEF, sid("VA"), "123456", "+1555", null), "approved"), "true");
            assertEquals(t.last().path, "/v2/Services/" + sid("VA") + "/VerificationCheck");
            assertEquals(t.last().body, "Code=123456&To=%2B1555");
            t.respondJson(200, "{\"sid\":\"VE1\",\"status\":\"pending\",\"valid\":false}");
            assertEquals(field(a.execute(DEF, sid("VA"), "000000", "+1555", null), "approved"), "false");
            expectError(() -> a.execute(DEF, sid("VA"), "1", null, null), "exactly one");
        }
    }

    @Test
    public void lookupEncodesThePlusAndPassesFields() throws Exception {
        try (FakeTwilio t = new FakeTwilio()) {
            t.respondJson(200, "{\"phone_number\":\"+15551234567\",\"valid\":true,\"national_format\":\"(555) 123-4567\",\"line_type_intelligence\":{\"type\":\"mobile\"}}");
            DictionaryValue d = withSessions(new LookupPhoneNumber(), t.sessions()).execute(DEF, "+1 555 123 4567", "line_type_intelligence,caller_name", null);
            assertEquals(t.last().path, "/v2/PhoneNumbers/%2B15551234567");
            assertTrue(t.last().query.contains("Fields=line_type_intelligence%2Ccaller_name"), t.last().query);
            assertEquals(field(d, "valid"), "true");
            assertEquals(field(d, "line_type_intelligence"), "{\"type\":\"mobile\"}");
        }
    }

    // ---- Intelligence / usage -------------------------------------------------------------

    @Test
    public void transcriptSentencesBecomeReadableText() throws Exception {
        try (FakeTwilio t = new FakeTwilio()) {
            t.respondJson(200, "{\"sentences\":[{\"media_channel\":1,\"transcript\":\"Hello\"},{\"media_channel\":2,\"transcript\":\"Hi there\"}],\"meta\":{\"next_page_url\":null}}");
            DictionaryValue d = withSessions(new GetTranscriptSentences(), t.sessions()).execute(DEF, sid("GT"), null);
            assertEquals(field(d, "text"), "[channel 1] Hello\n[channel 2] Hi there");
            assertEquals(field(d, "count"), "2");
        }
    }

    @Test
    public void usageTotalsThePricedRecords() throws Exception {
        try (FakeTwilio t = new FakeTwilio()) {
            t.respondJson(200, "{\"usage_records\":[{\"category\":\"sms\",\"price\":\"1.25\"},{\"category\":\"calls\",\"price\":\"0.0750\"},{\"category\":\"x\",\"price\":null}],\"next_page_uri\":null}");
            DictionaryValue d = withSessions(new GetUsage(), t.sessions()).execute(DEF, "ThisMonth", null, null, null, null);
            assertEquals(field(d, "total_price"), "1.3250");
            assertTrue(t.last().path.endsWith("/Usage/Records/ThisMonth.json"), t.last().path);
        }
    }

    @Test
    public void createTranscriptSendsChannelJson() throws Exception {
        try (FakeTwilio t = new FakeTwilio()) {
            t.respondJson(201, "{\"sid\":\"" + sid("GT") + "\",\"status\":\"queued\"}");
            withSessions(new CreateTranscript(), t.sessions()).execute(DEF, sid("GA"), sid("RE"), null, "call-42");
            assertEquals(t.last().path, "/v2/Transcripts");
            assertTrue(t.last().body.contains("Channel=%7B%22media_properties%22%3A%7B%22source_sid%22%3A%22" + sid("RE")), t.last().body);
            assertTrue(t.last().body.contains("CustomerKey=call-42"));
        }
    }

    // ---- Generic / TwiML / security -------------------------------------------------------

    @Test
    public void sendApiRequestSubstitutesAccountAndBlocksOtherHosts() throws Exception {
        try (FakeTwilio t = new FakeTwilio()) {
            t.respondJson(200, "{\"ok\":true}");
            Map<String, Value> q = new LinkedHashMap<>();
            q.put("PageSize", new StringValue("5"));
            DictionaryValue d = withSessions(new SendApiRequest(), t.sessions()).execute(DEF, "GET", "api", "/2010-04-01/Accounts/{AccountSid}/Calls.json", q, null);
            assertEquals(t.last().path, "/2010-04-01/Accounts/" + FakeTwilio.ACCOUNT + "/Calls.json");
            assertEquals(t.last().query, "PageSize=5");
            assertEquals(field(d, "json"), "{\"ok\":true}");
            SendApiRequest a = withSessions(new SendApiRequest(), t.sessions());
            expectError(() -> a.execute(DEF, "GET", "api", "https://evil.example/x", null, null), "relative");
            expectError(() -> a.execute(DEF, "GET", "evil.example/x", "/x", null, null), "Product");
        }
    }

    @Test
    public void sendApiRequestPostsJsonBodies() throws Exception {
        try (FakeTwilio t = new FakeTwilio()) {
            t.respondJson(201, "{}");
            withSessions(new SendApiRequest(), t.sessions()).execute(DEF, "POST", "conversations", "/v1/Conversations", null, "{\"friendly_name\":\"x\"}");
            assertEquals(t.last().headers.get("content-type"), "application/json");
            assertEquals(t.last().body, "{\"friendly_name\":\"x\"}");
        }
    }

    @Test
    public void conversationRelayBuilderProducesTwiml() {
        Map<String, Value> custom = new LinkedHashMap<>();
        custom.put("searchId", new StringValue("abc123"));
        StringValue v = new BuildConversationRelayTwiml().execute("wss://agent.example.com/relay", "Hello!", "en-US",
                "ElevenLabs", "Rachel", "default", null, "Concord, Graham", "speech", true, null, null, custom);
        String x = v.get();
        assertTrue(x.contains("<ConversationRelay url=\"wss://agent.example.com/relay\" welcomeGreeting=\"Hello!\" language=\"en-US\" ttsProvider=\"ElevenLabs\" voice=\"Rachel\" hints=\"Concord, Graham\" interruptible=\"speech\" dtmfDetection=\"true\">"), x);
        assertTrue(x.contains("<Parameter name=\"searchId\" value=\"abc123\"/>"), x);
        assertFalse(x.contains("transcriptionProvider"), x);
        expectError(() -> new BuildConversationRelayTwiml().execute("https://not-wss", null, "en-US", "default", null, "default", null, null, "default", false, null, null, null), "wss://");
    }

    @Test
    public void validateSignatureActionUsesDocumentedVector() {
        Map<String, Value> form = new LinkedHashMap<>();
        form.put("CallSid", new StringValue("CA1234567890ABCDE"));
        form.put("Caller", new StringValue("+14158675310"));
        form.put("Digits", new StringValue("1234"));
        form.put("From", new StringValue("+14158675310"));
        form.put("To", new StringValue("+18005551212"));
        BooleanValue ok = new ValidateSignature().execute(new SecureString("12345".toCharArray()),
                "https://example.com/myapp.php?foo=1&bar=2", "L/OH5YylLD5NRKLltdqwSvS0BnU=", form, null);
        assertTrue(ok.get());
        BooleanValue bad = new ValidateSignature().execute(new SecureString("12345".toCharArray()),
                "https://example.com/myapp.php?foo=1&bar=2", "AAAAAAAAAAAAAAAAAAAAAAAAAAA=", form, null);
        assertFalse(bad.get());
    }

    // ---- Session lifecycle ----------------------------------------------------------------

    @Test
    public void connectRejectsBadInputsWithoutTouchingTheNetwork() {
        Connect c = new Connect();
        c.setSessions(new java.util.HashMap<>());
        SecureString tok = new SecureString("token".toCharArray());
        expectError(() -> c.execute(DEF, "not-a-sid", tok, null, null, null, 30.0, 2.0, "raise", false), "Account SID");
        expectError(() -> c.execute(DEF, FakeTwilio.ACCOUNT, tok, "AC" + "c".repeat(32), null, null, 30.0, 2.0, "raise", false), "API Key SID");
        expectError(() -> c.execute(DEF, FakeTwilio.ACCOUNT, tok, null, "au1", null, 30.0, 2.0, "raise", false), "together");
        expectError(() -> c.execute(DEF, FakeTwilio.ACCOUNT, tok, null, "au1", "sydney", 30.0, 2.0, "raise", false), "API Key");
    }

    @Test
    public void connectStoresASessionAndReconnectReplacesIt() {
        Connect c = new Connect();
        Map<String, Object> sessions = new java.util.HashMap<>();
        c.setSessions(sessions);
        SecureString tok = new SecureString("token".toCharArray());
        DictionaryValue d = c.execute(DEF, FakeTwilio.ACCOUNT, tok, null, null, null, 30.0, 2.0, "return", false);
        assertEquals(field(d, "auth_mode"), "auth_token");
        Object first = sessions.get(DEF);
        assertNotNull(first);
        c.execute(DEF, FakeTwilio.ACCOUNT, tok, "SK" + "c".repeat(32), null, null, 30.0, 2.0, "return", false);
        assertNotSame(sessions.get(DEF), first);
    }

    @Test
    public void disconnectIsIdempotentAndWipesTheSession() throws Exception {
        try (FakeTwilio t = new FakeTwilio()) {
            Map<String, Object> sessions = t.sessions();
            Disconnect d = withSessions(new Disconnect(), sessions);
            assertTrue(d.execute(DEF).get().contains("closed"));
            assertFalse(sessions.containsKey(DEF));
            assertTrue(d.execute(DEF).get().contains("No open"));
        }
    }

    // ---- helpers --------------------------------------------------------------------------

    private interface Thrower { void run() throws Exception; }

    private static void expectError(Thrower t, String messagePart) {
        BotCommandException e = expectThrows(BotCommandException.class, () -> t.run());
        assertTrue(e.getMessage().contains(messagePart), "expected '" + messagePart + "' in: " + e.getMessage());
    }
}
