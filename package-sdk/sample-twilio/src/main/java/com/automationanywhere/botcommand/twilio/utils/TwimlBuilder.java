package com.automationanywhere.botcommand.twilio.utils;

import java.util.Map;

/** Builds TwiML documents with proper XML escaping. Pure logic, no Twilio calls. */
public final class TwimlBuilder {

    private static final String HEADER = "<?xml version=\"1.0\" encoding=\"UTF-8\"?>";

    private TwimlBuilder() {}

    public static String escape(String s) {
        if (s == null) {
            return "";
        }
        StringBuilder sb = new StringBuilder(s.length() + 8);
        for (char ch : s.toCharArray()) {
            switch (ch) {
                case '&': sb.append("&amp;"); break;
                case '<': sb.append("&lt;"); break;
                case '>': sb.append("&gt;"); break;
                case '"': sb.append("&quot;"); break;
                case '\'': sb.append("&apos;"); break;
                default: sb.append(ch);
            }
        }
        return sb.toString();
    }

    private static void attr(StringBuilder sb, String name, String value) {
        if (!Validate.blank(value)) {
            sb.append(' ').append(name).append("=\"").append(escape(value.trim())).append('"');
        }
    }

    /**
     * {@code <Connect><ConversationRelay .../></Connect>}. {@code attributes} are written in the given
     * order, blank values skipped; {@code parameters} become {@code <Parameter name value/>} children
     * that arrive in the WebSocket setup message as customParameters.
     */
    public static String conversationRelay(String connectAction, Map<String, String> attributes, Map<String, String> parameters) {
        String url = attributes.get("url");
        if (Validate.blank(url) || !url.trim().toLowerCase().startsWith("wss://")) {
            throw new IllegalArgumentException("ConversationRelay requires a WebSocket URL starting with wss:// but was '" + (url == null ? "" : url) + "'.");
        }
        StringBuilder sb = new StringBuilder(HEADER).append("<Response><Connect");
        attr(sb, "action", connectAction);
        sb.append("><ConversationRelay");
        for (Map.Entry<String, String> e : attributes.entrySet()) {
            attr(sb, e.getKey(), e.getValue());
        }
        if (parameters == null || parameters.isEmpty()) {
            sb.append("/>");
        } else {
            sb.append('>');
            for (Map.Entry<String, String> p : parameters.entrySet()) {
                sb.append("<Parameter");
                attr(sb, "name", p.getKey());
                sb.append(" value=\"").append(escape(p.getValue() == null ? "" : p.getValue())).append("\"/>");
            }
            sb.append("</ConversationRelay>");
        }
        return sb.append("</Connect></Response>").toString();
    }

    /** {@code <Say>} with optional pause before it and hangup after it. */
    public static String say(String text, String voice, String language, int pauseSeconds, boolean hangup) {
        if (Validate.blank(text)) {
            throw new IllegalArgumentException("Text to speak is required.");
        }
        StringBuilder sb = new StringBuilder(HEADER).append("<Response>");
        if (pauseSeconds > 0) {
            sb.append("<Pause length=\"").append(pauseSeconds).append("\"/>");
        }
        sb.append("<Say");
        attr(sb, "voice", voice);
        attr(sb, "language", language);
        sb.append('>').append(escape(text)).append("</Say>");
        if (hangup) {
            sb.append("<Hangup/>");
        }
        return sb.append("</Response>").toString();
    }
}
