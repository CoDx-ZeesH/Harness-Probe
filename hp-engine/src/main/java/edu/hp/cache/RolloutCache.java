package edu.hp.cache;

import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.security.NoSuchAlgorithmException;
import java.util.HexFormat;
import java.util.LinkedHashMap;
import java.util.Map;
import java.util.Objects;
import java.util.Optional;

public final class RolloutCache {

    private final int maxEntries;
    private final Map<String, String> entries;

    public RolloutCache(int maxEntries) {
        if (maxEntries <= 0) {
            throw new IllegalArgumentException("maxEntries must be positive");
        }
        this.maxEntries = maxEntries;
        this.entries = new LinkedHashMap<>(16, 0.75f, true) {
            @Override
            protected boolean removeEldestEntry(Map.Entry<String, String> eldest) {
                return size() > RolloutCache.this.maxEntries;
            }
        };
    }

    public static String cacheKey(String configId, String probeId, String episodeId, String rawOutput) {
        String payload = Objects.toString(configId, "") + "\0"
                + Objects.toString(probeId, "") + "\0"
                + Objects.toString(episodeId, "") + "\0"
                + Objects.toString(rawOutput, "");
        return sha256Hex(payload);
    }

    private static String sha256Hex(String value) {
        try {
            MessageDigest digest = MessageDigest.getInstance("SHA-256");
            byte[] hash = digest.digest(value.getBytes(StandardCharsets.UTF_8));
            return HexFormat.of().formatHex(hash);
        } catch (NoSuchAlgorithmException ex) {
            throw new IllegalStateException("SHA-256 not available", ex);
        }
    }

    public synchronized Optional<String> get(String key) {
        return Optional.ofNullable(entries.get(key));
    }

    public synchronized void put(String key, String summary) {
        Objects.requireNonNull(key, "key must not be null");
        Objects.requireNonNull(summary, "summary must not be null");
        entries.put(key, summary);
    }

    public synchronized int size() {
        return entries.size();
    }
}