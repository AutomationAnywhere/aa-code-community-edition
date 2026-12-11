package com.automationanywhere.botcommand.twilio;

import com.automationanywhere.botcommand.data.Value;
import com.automationanywhere.botcommand.data.impl.BooleanValue;
import com.automationanywhere.botcommand.data.impl.DictionaryValue;
import com.automationanywhere.botcommand.data.impl.StringValue;
import com.automationanywhere.botcommand.exception.BotCommandException;
import com.automationanywhere.botcommand.twilio.utils.*;
import com.automationanywhere.commandsdk.annotations.*;
import com.automationanywhere.commandsdk.annotations.rules.NotEmpty;
import com.automationanywhere.commandsdk.annotations.rules.CredentialAllowPassword;
import com.automationanywhere.commandsdk.model.AllowedTarget;
import com.automationanywhere.commandsdk.model.AttributeType;
import com.automationanywhere.commandsdk.model.DataType;
import com.automationanywhere.core.security.SecureString;
import com.google.gson.*;
import org.apache.logging.log4j.LogManager;
import org.apache.logging.log4j.Logger;

import java.net.URI;
import java.nio.file.*;
import java.util.*;

/** Returns usage records (cost and counts per category) for a period, e.g. this month's SMS and voice spend. */
@BotCommand
@CommandPkg(
        name = "getUsage",
        label = "Account: Get usage",
        description = "Returns usage records (cost and counts per category) for a period, e.g. this month's SMS and voice spend.",
        node_label = "Get usage ({{period}})",
        icon = "pkg.svg",
        comment = true,
        allowed_agent_targets = {AllowedTarget.WINDOWS, AllowedTarget.MAC_OS},
        return_type = DataType.DICTIONARY,
        return_sub_type = DataType.STRING,
        return_label = "Assign the result to",
        return_description = "Dictionary with items (JSON array of usage records), total_price (sum of priced records), count and the standard envelope keys.",
        return_required = true)
public class GetUsage {

    private static final Logger logger = LogManager.getLogger(GetUsage.class);

    @Sessions
    private Map<String, Object> sessions;

    @Execute
    public DictionaryValue execute(
            @Idx(index = "1", type = AttributeType.TEXT)
            @Pkg(label = "Session name", description = "Name of the Twilio session opened by the Connect action.", default_value = "Default", default_value_type = DataType.STRING)
            @NotEmpty
            String sessionName,

            @Idx(index = "2", type = AttributeType.SELECT, options = {
                    @Idx.Option(index = "2.1", pkg = @Pkg(label = "This month", value = "ThisMonth")),
                    @Idx.Option(index = "2.2", pkg = @Pkg(label = "Last month", value = "LastMonth")),
                    @Idx.Option(index = "2.3", pkg = @Pkg(label = "Today", value = "Today")),
                    @Idx.Option(index = "2.4", pkg = @Pkg(label = "Yesterday", value = "Yesterday")),
                    @Idx.Option(index = "2.5", pkg = @Pkg(label = "Daily", value = "Daily")),
                    @Idx.Option(index = "2.6", pkg = @Pkg(label = "Monthly", value = "Monthly")),
                    @Idx.Option(index = "2.7", pkg = @Pkg(label = "Yearly", value = "Yearly")),
                    @Idx.Option(index = "2.8", pkg = @Pkg(label = "All time", value = "AllTime"))
            })
            @Pkg(label = "Period", default_value = "ThisMonth", default_value_type = DataType.STRING)
            @NotEmpty
            String period,

            @Idx(index = "3", type = AttributeType.TEXT)
            @Pkg(label = "Category", description = "Optional usage category, e.g. sms, calls, totalprice.")
            String category,

            @Idx(index = "4", type = AttributeType.TEXT)
            @Pkg(label = "Start date", description = "YYYY-MM-DD. Applies to Daily, Monthly, Yearly and All time.")
            String startDate,

            @Idx(index = "5", type = AttributeType.TEXT)
            @Pkg(label = "End date", description = "YYYY-MM-DD. Applies to Daily, Monthly, Yearly and All time.")
            String endDate,

            @Idx(index = "6", type = AttributeType.NUMBER)
            @Pkg(label = "Maximum records", description = "Max 5,000.", default_value = "100", default_value_type = DataType.NUMBER)
            Double limit) {
        return ActionRunner.run(sessions, sessionName, "Get usage", c -> {
            String sub = "AllTime".equals(period) ? "Usage/Records.json" : "Usage/Records/" + Validate.segment("Period", period) + ".json";
            Params p = new Params().add("Category", category);
            if ("AllTime".equals(period) || "Daily".equals(period) || "Monthly".equals(period) || "Yearly".equals(period)) {
                p.add("StartDate", startDate).add("EndDate", endDate);
            }
            TwilioResponse r = TwilioHttp.getAll(c, "api", c.apiPath(sub), p, "usage_records", Validate.limit(limit, 100, 5000));
            java.math.BigDecimal total = java.math.BigDecimal.ZERO;
            JsonObject o = r.object();
            if (o != null && o.has("usage_records") && o.get("usage_records").isJsonArray()) {
                for (JsonElement el : o.getAsJsonArray("usage_records")) {
                    String price = Json.str(el.getAsJsonObject(), "price");
                    if (!price.isEmpty()) {
                        try { total = total.add(new java.math.BigDecimal(price)); } catch (NumberFormatException ignored) { }
                    }
                }
            }
            return Result.of(r).list("usage_records").put("total_price", total.toPlainString());
        });
    }

    public void setSessions(Map<String, Object> sessions) {
        this.sessions = sessions;
    }
}
