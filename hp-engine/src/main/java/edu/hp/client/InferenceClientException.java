package edu.hp.client;

public final class InferenceClientException extends RuntimeException {

    private final int statusCode;

    public InferenceClientException(String message) {
        super(message);
        this.statusCode = -1;
    }

    public InferenceClientException(String message, int statusCode) {
        super(message);
        this.statusCode = statusCode;
    }

    public InferenceClientException(String message, Throwable cause) {
        super(message, cause);
        this.statusCode = -1;
    }

    public int statusCode() {
        return statusCode;
    }
}