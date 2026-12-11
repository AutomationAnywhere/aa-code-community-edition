package com.automationanywhere.botcommand.twilio;

import com.automationanywhere.botcommand.data.impl.DictionaryValue;
import com.automationanywhere.botcommand.exception.BotCommandException;
import com.automationanywhere.core.security.SecureString;
import com.google.gson.JsonArray;
import com.google.gson.JsonParser;
import org.testng.SkipException;
import org.testng.annotations.BeforeClass;
import org.testng.annotations.Test;

import java.nio.file.Files;
import java.nio.file.Path;
import java.util.HashMap;
import java.util.Map;

import static com.automationanywhere.botcommand.twilio.FakeTwilio.field;
import static org.testng.Assert.*;

/**
 * Read-only checks against a real Twilio account. Skipped unless TWILIO_ACCOUNT_SID and
 * TWILIO_AUTH_TOKEN are set in the environment. Nothing here sends a message, places a call,
 * buys a number or deletes anything.
 */
@Test(groups = "live")
public class LiveTwilioTest {

    private final Map<String, Object> sessions = new HashMap<>();
    private String accountSid;
    private String ownNumber;

    @BeforeClass
    public void connect() {
        accountSid = System.getenv("TWILIO_ACCOUNT_SID");
        String token = System.getenv("TWILIO_AUTH_TOKEN");
        ownNumber = System.getenv("TWILIO_PHONE_NUMBER");
        if (accountSid == null || accountSid.isBlank() || token == null || token.isBlank()) {
            throw new SkipException("Set TWILIO_ACCOUNT_SID and TWILIO_AUTH_TOKEN to run the live tests.");
        }
        Connect c = new Connect();
        c.setSessions(sessions);
        DictionaryValue d = c.execute("Default", accountSid, new SecureString(token.toCharArray()), null, null, null, 30.0, 2.0, "raise", true);
        assertFalse(field(d, "account_status").isEmpty(), "Connect should have fetched the account");
    }

    private <T> T with(T action) throws Exception {
        action.getClass().getMethod("setSessions", Map.class).invoke(action, sessions);
        return action;
    }

    @Test
    public void accountAndBalance() throws Exception {
        DictionaryValue a = with(new GetAccount()).execute("Default");
        assertEquals(field(a, "sid"), accountSid);
        assertEquals(field(a, "twilio_status"), "active");
        DictionaryValue b = with(new GetBalance()).execute("Default");
        assertFalse(field(b, "currency").isEmpty());
    }

    @Test
    public void listsMessagesCallsAndNumbers() throws Exception {
        assertEquals(field(with(new ListMessages()).execute("Default", null, null, null, null, 3.0), "status"), "success");
        assertEquals(field(with(new ListCalls()).execute("Default", "any", null, null, null, null, 3.0), "status"), "success");
        DictionaryValue nums = with(new ListIncomingNumbers()).execute("Default", null, null, 10.0);
        assertTrue(Integer.parseInt(field(nums, "count")) >= 1, "account should own at least one number");
    }

    @Test
    public void searchesAvailableNumbersWithoutBuying() throws Exception {
        DictionaryValue d = with(new SearchAvailableNumbers()).execute("Default", "US", "Local", null, null, true, false, false, 3.0);
        assertEquals(field(d, "status"), "success");
    }

    @Test
    public void usageThisMonth() throws Exception {
        DictionaryValue d = with(new GetUsage()).execute("Default", "ThisMonth", null, null, null, 50.0);
        assertEquals(field(d, "status"), "success");
        assertFalse(field(d, "total_price").isEmpty());
    }

    @Test
    public void lookupOwnNumber() throws Exception {
        if (ownNumber == null || ownNumber.isBlank()) {
            throw new SkipException("TWILIO_PHONE_NUMBER not set");
        }
        DictionaryValue d = with(new LookupPhoneNumber()).execute("Default", ownNumber, null, null);
        assertEquals(field(d, "valid"), "true");
    }

    @Test
    public void recordingsListAndDownload() throws Exception {
        DictionaryValue list = with(new ListRecordings()).execute("Default", null, null, null, 5.0);
        JsonArray items = JsonParser.parseString(field(list, "items")).getAsJsonArray();
        if (items.size() == 0) {
            throw new SkipException("Account has no recordings to download");
        }
        String sid = items.get(0).getAsJsonObject().get("sid").getAsString();
        DictionaryValue meta = with(new GetRecording()).execute("Default", sid);
        assertEquals(field(meta, "sid"), sid);
        Path dir = Files.createTempDirectory("twilio-live");
        try {
            DictionaryValue dl = with(new DownloadRecording()).execute("Default", sid, "mp3", dir.toString(), null);
            assertTrue(Integer.parseInt(field(dl, "bytes")) > 1000, "downloaded audio should not be tiny");
            assertTrue(Files.size(Path.of(field(dl, "path"))) > 1000);
        } finally {
            try (var s = Files.walk(dir)) {
                s.sorted(java.util.Comparator.reverseOrder()).forEach(p -> p.toFile().delete());
            }
        }
    }

    @Test
    public void wrongTokenFailsOnConnectWithAdvice() {
        Connect c = new Connect();
        c.setSessions(new HashMap<>());
        BotCommandException e = expectThrows(BotCommandException.class, () ->
                c.execute("Bad", accountSid, new SecureString("not-the-token".toCharArray()), null, null, null, 30.0, 0.0, "raise", true));
        assertTrue(e.getMessage().contains("rejected the credentials"), e.getMessage());
    }

    @Test
    public void notFoundIsExplained() throws Exception {
        GetMessage g = with(new GetMessage());
        BotCommandException e = expectThrows(BotCommandException.class, () -> g.execute("Default", "SM" + "0".repeat(32)));
        assertTrue(e.getMessage().contains("HTTP 404"), e.getMessage());
    }
}
