package com.automationanywhere.botcommand.twilio.utils;

import javax.crypto.Mac;
import javax.crypto.spec.SecretKeySpec;
import java.net.URI;
import java.nio.charset.StandardCharsets;
import java.security.GeneralSecurityException;
import java.security.MessageDigest;
import java.util.ArrayList;
import java.util.Base64;
import java.util.Collections;
import java.util.List;
import java.util.Map;
import java.util.TreeMap;

/**
 * Twilio request validation: base64(HMAC-SHA1(authToken, url + sorted key/value pairs)). Tries
 * the URL as given and with the default port toggled, because proxies often add or drop ":443".
 */
public final class SignatureValidator {

    private SignatureValidator() {}

    public static String sign(String authToken, String url, Map<String, List<String>> params) {
        StringBuilder data = new StringBuilder(url);
        if (params != null) {
            TreeMap<String, List<String>> sorted = new TreeMap<>(params);
            for (Map.Entry<String, List<String>> e : sorted.entrySet()) {
                List<String> vals = new ArrayList<>(e.getValue());
                Collections.sort(vals);
                for (String v : vals) {
                    data.append(e.getKey()).append(v);
                }
            }
        }
        try {
            Mac mac = Mac.getInstance("HmacSHA1");
            mac.init(new SecretKeySpec(authToken.getBytes(StandardCharsets.UTF_8), "HmacSHA1"));
            return Base64.getEncoder().encodeToString(mac.doFinal(data.toString().getBytes(StandardCharsets.UTF_8)));
        } catch (GeneralSecurityException e) {
            throw new IllegalStateException("HMAC-SHA1 is unavailable on this JVM: " + e.getMessage(), e);
        }
    }

    public static boolean validate(String authToken, String url, Map<String, List<String>> params, String signatureHeader) {
        if (Validate.blank(signatureHeader) || Validate.blank(authToken) || Validate.blank(url)) {
            return false;
        }
        byte[] provided = signatureHeader.trim().getBytes(StandardCharsets.UTF_8);
        for (String candidate : urlVariants(url.trim())) {
            byte[] expected = sign(authToken, candidate, params).getBytes(StandardCharsets.UTF_8);
            if (MessageDigest.isEqual(expected, provided)) { // constant-time compare
                return true;
            }
        }
        return false;
    }

    /**
     * JSON webhooks: Twilio appends {@code bodySHA256=<hex sha-256 of the body>} to the URL and signs
     * only that URL. Both the hash and the signature must match.
     */
    public static boolean validateJsonBody(String authToken, String url, String rawBody, String signatureHeader) {
        if (rawBody == null || Validate.blank(url)) {
            return false;
        }
        String claimed = null;
        String query = URI.create(url.trim()).getRawQuery();
        if (query != null) {
            for (String pair : query.split("&")) {
                if (pair.startsWith("bodySHA256=")) {
                    claimed = pair.substring("bodySHA256=".length());
                }
            }
        }
        if (claimed == null) {
            return false;
        }
        try {
            byte[] digest = MessageDigest.getInstance("SHA-256").digest(rawBody.getBytes(StandardCharsets.UTF_8));
            StringBuilder hex = new StringBuilder();
            for (byte b : digest) {
                hex.append(String.format("%02x", b));
            }
            if (!MessageDigest.isEqual(hex.toString().getBytes(StandardCharsets.UTF_8), claimed.toLowerCase().getBytes(StandardCharsets.UTF_8))) {
                return false;
            }
        } catch (GeneralSecurityException e) {
            throw new IllegalStateException("SHA-256 is unavailable on this JVM: " + e.getMessage(), e);
        }
        return validate(authToken, url, null, signatureHeader);
    }

    static List<String> urlVariants(String url) {
        List<String> out = new ArrayList<>();
        out.add(url);
        try {
            URI u = URI.create(url);
            String scheme = u.getScheme();
            int defaultPort = "https".equalsIgnoreCase(scheme) ? 443 : "http".equalsIgnoreCase(scheme) ? 80 : -1;
            if (defaultPort > 0 && u.getHost() != null) {
                String rest = (u.getRawPath() == null ? "" : u.getRawPath())
                        + (u.getRawQuery() == null ? "" : "?" + u.getRawQuery());
                String withPort = scheme + "://" + (u.getRawUserInfo() == null ? "" : u.getRawUserInfo() + "@") + u.getHost() + ":" + defaultPort + rest;
                String withoutPort = scheme + "://" + (u.getRawUserInfo() == null ? "" : u.getRawUserInfo() + "@") + u.getHost() + rest;
                if (u.getPort() == -1) {
                    out.add(withPort);
                } else if (u.getPort() == defaultPort) {
                    out.add(withoutPort);
                }
            }
        } catch (IllegalArgumentException ignored) {
            // unparsable URL: validate it exactly as given
        }
        return out;
    }
}
