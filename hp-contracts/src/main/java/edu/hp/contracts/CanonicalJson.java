package edu.hp.contracts;

import java.math.BigDecimal;
import java.math.BigInteger;
import java.util.Comparator;
import java.util.List;
import java.util.Map;
import java.util.Objects;
import java.util.TreeMap;

public final class CanonicalJson {

    private static final Comparator<String> CODE_POINT_COMPARATOR = (a, b) -> {
        int lenA = a.length();
        int lenB = b.length();
        int i = 0;
        int j = 0;
        while (i < lenA && j < lenB) {
            int cpA = a.codePointAt(i);
            int cpB = b.codePointAt(j);
            if (cpA != cpB) {
                return Integer.compare(cpA, cpB);
            }
            i += Character.charCount(cpA);
            j += Character.charCount(cpB);
        }
        return Integer.compare(lenA - i, lenB - j);
    };

    private CanonicalJson() {
    }

    public static String encode(Object value) {
        StringBuilder sb = new StringBuilder();
        writeValue(sb, value);
        return sb.toString();
    }

    public static String formatDecimal6(double value) {
        if (Double.isNaN(value) || Double.isInfinite(value)) {
            throw new IllegalArgumentException("CFG_DECIMAL_INVALID: non-finite double");
        }
        BigDecimal bd = BigDecimal.valueOf(value);
        return formatDecimal6(bd);
    }

    public static String formatDecimal6(BigDecimal value) {
        Objects.requireNonNull(value, "CFG_DECIMAL_INVALID: decimal must not be null");
        BigDecimal normalized = value.stripTrailingZeros();
        int scale = Math.max(0, normalized.scale());
        if (scale > 6) {
            throw new IllegalArgumentException(
                    "CFG_DECIMAL_INVALID: decimal exceeds 6 fractional digits: " + value.toPlainString()
            );
        }
        BigDecimal scaled = normalized.setScale(6);
        if (scaled.compareTo(BigDecimal.ZERO) == 0) {
            return "0.000000";
        }
        return scaled.toPlainString();
    }

    @SuppressWarnings("unchecked")
    private static void writeValue(StringBuilder sb, Object value) {
        if (value == null) {
            sb.append("null");
        } else if (value instanceof Boolean b) {
            sb.append(b ? "true" : "false");
        } else if (value instanceof Byte || value instanceof Short
                || value instanceof Integer || value instanceof Long
                || value instanceof BigInteger) {
            sb.append(value.toString());
        } else if (value instanceof BigDecimal bd) {
            sb.append('"').append(formatDecimal6(bd)).append('"');
        } else if (value instanceof Double || value instanceof Float) {
            sb.append('"').append(formatDecimal6(((Number) value).doubleValue())).append('"');
        } else if (value instanceof String s) {
            writeString(sb, s);
        } else if (value instanceof Enum<?> e) {
            writeString(sb, e.name());
        } else if (value instanceof Map<?, ?> rawMap) {
            TreeMap<String, Object> sorted = new TreeMap<>(CODE_POINT_COMPARATOR);
            for (Map.Entry<?, ?> entry : rawMap.entrySet()) {
                if (!(entry.getKey() instanceof String key)) {
                    throw new IllegalArgumentException("CFG_CANONICAL_JSON_INVALID: map key must be String");
                }
                sorted.put(key, entry.getValue());
            }
            sb.append('{');
            boolean first = true;
            for (Map.Entry<String, Object> entry : sorted.entrySet()) {
                if (!first) {
                    sb.append(',');
                }
                first = false;
                writeString(sb, entry.getKey());
                sb.append(':');
                writeValue(sb, entry.getValue());
            }
            sb.append('}');
        } else if (value instanceof List<?> list) {
            sb.append('[');
            for (int i = 0; i < list.size(); i++) {
                if (i > 0) {
                    sb.append(',');
                }
                writeValue(sb, list.get(i));
            }
            sb.append(']');
        } else {
            throw new IllegalArgumentException(
                    "CFG_CANONICAL_JSON_INVALID: unsupported type " + value.getClass().getName()
            );
        }
    }

    private static void writeString(StringBuilder sb, String s) {
        sb.append('"');
        int i = 0;
        int len = s.length();
        while (i < len) {
            int cp = s.codePointAt(i);
            switch (cp) {
                case '"' -> sb.append("\\\"");
                case '\\' -> sb.append("\\\\");
                case '\b' -> sb.append("\\b");
                case '\f' -> sb.append("\\f");
                case '\n' -> sb.append("\\n");
                case '\r' -> sb.append("\\r");
                case '\t' -> sb.append("\\t");
                default -> {
                    if (cp <= 0x1F) {
                        sb.append(String.format("\\u%04x", cp));
                    } else {
                        sb.appendCodePoint(cp);
                    }
                }
            }
            i += Character.charCount(cp);
        }
        sb.append('"');
    }
}