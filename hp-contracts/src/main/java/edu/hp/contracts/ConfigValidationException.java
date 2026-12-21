package edu.hp.contracts;

import java.util.List;
import java.util.Objects;

public final class ConfigValidationException extends RuntimeException {

    public record ValidationError(String code, String field, String message) {
        public ValidationError {
            Objects.requireNonNull(code, "code must not be null");
            Objects.requireNonNull(field, "field must not be null");
            Objects.requireNonNull(message, "message must not be null");
        }
    }

    private final List<ValidationError> errors;

    public ConfigValidationException(List<ValidationError> errors) {
        super(formatMessage(errors));
        Objects.requireNonNull(errors, "errors must not be null");
        if (errors.isEmpty()) {
            throw new IllegalArgumentException("errors must not be empty");
        }
        this.errors = List.copyOf(errors);
    }

    public List<ValidationError> errors() {
        return errors;
    }

    private static String formatMessage(List<ValidationError> errors) {
        if (errors == null || errors.isEmpty()) {
            return "Configuration validation failed";
        }
        StringBuilder sb = new StringBuilder("Configuration validation failed:");
        for (ValidationError err : errors) {
            sb.append(" [").append(err.code()).append(" ").append(err.field()).append(": ").append(err.message()).append("]");
        }
        return sb.toString();
    }
}