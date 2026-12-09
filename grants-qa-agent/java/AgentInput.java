package base;

import com.google.gson.JsonObject;
import com.google.gson.JsonParser;
import java.io.BufferedReader;
import java.io.InputStreamReader;
import java.nio.charset.StandardCharsets;
import java.util.concurrent.LinkedBlockingQueue;

/** One stdin reader for the worker and its interactive password actions. */
public final class AgentInput {
    private static final LinkedBlockingQueue<String> lines = new LinkedBlockingQueue<>();
    private static final String END = new String("EOF");
    static {
        Thread reader = new Thread(() -> {
            try {
                BufferedReader input = new BufferedReader(new InputStreamReader(System.in, StandardCharsets.UTF_8));
                String line;
                while ((line = input.readLine()) != null) lines.add(line);
            } catch (java.io.IOException ignored) {}
            finally { lines.add(END); }
        }, "agent-private-input");
        reader.setDaemon(true);
        reader.start();
    }
    public static String nextLine() {
        try {
            String value = lines.take();
            if (value == END) { lines.add(END); return null; }
            return value;
        } catch (InterruptedException error) { Thread.currentThread().interrupt(); return null; }
    }
    public static JsonObject next() {
        String value = nextLine();
        return value == null ? null : JsonParser.parseString(value).getAsJsonObject();
    }
    public static JsonObject poll() {
        String value = lines.poll();
        if (value == END) { lines.add(END); return JsonParser.parseString("{\"action\":\"cancel\"}").getAsJsonObject(); }
        return value == null ? null : JsonParser.parseString(value).getAsJsonObject();
    }
}
