package base;

import static com.microsoft.playwright.assertions.PlaywrightAssertions.assertThat;

import com.microsoft.playwright.Page;
import com.microsoft.playwright.BrowserContext;
import java.nio.file.Path;
import com.microsoft.playwright.options.AriaRole;
import java.util.regex.Pattern;

public final class QaEnvironment {
    private QaEnvironment() {}

    private static final java.util.Map<String, String> credentials = new java.util.HashMap<>();

    public static void useCredentials(com.google.gson.JsonObject values) {
        if (values != null) for (String key : java.util.List.of("GRANTS_EMAIL", "GRANTS_PASSWORD"))
            if (values.has(key)) credentials.put(key, values.get(key).getAsString());
    }

    public static String actionValue(String key, String fallback) {
        return System.getProperty("qa.action." + key, System.getenv().getOrDefault(key, fallback));
    }

    public static String reportValue(String key, String fallback) {
        return System.getProperty("qa.report." + key, System.getenv().getOrDefault("QA_REPORT_" + key, fallback));
    }

    public static String url(String path) {
        String origin = System.getenv("GRANTS_URL");
        if (origin == null || origin.isBlank()) {
            throw new IllegalStateException("GRANTS_URL is required.");
        }
        return origin + path;
    }

    public static String credential(String name) {
        String value = credentials.getOrDefault(name, System.getenv(name));
        if (value == null || value.isBlank()) {
            throw new IllegalStateException("QA credentials are missing for login.");
        }
        return value;
    }

    public static void openLogin(Page page) {
        page.navigate(url("/login/"));
        try {
            assertThat(page).hasURL(route("/login", "/?(?:[?#].*)?$"));
            assertThat(page.locator("#email")).isVisible();
            assertThat(page.locator("#password")).isVisible();
            assertThat(page.locator("#email")).hasValue("");
            assertThat(page.locator("#password")).hasValue("");
        } catch (AssertionError error) {
            throw new IllegalStateException("QA_LOGIN_FORM_REQUIRED", error);
        }
    }

    public static void openForgotPassword(Page page) {
        openLogin(page);
        page.getByText("Forgot Password?", new Page.GetByTextOptions().setExact(true)).click();
        try {
            assertThat(page).hasURL(route("/forgot-password", "/?(?:[?#].*)?$"));
            assertThat(page.locator("#email")).isVisible();
        } catch (AssertionError error) {
            throw new IllegalStateException("QA_FORGOT_PASSWORD_FORM_REQUIRED", error);
        }
    }

    public static void saveAuthentication(BrowserContext context) {
        String target = System.getProperty("qa.auth.output");
        if (target != null) {
            context.storageState(new BrowserContext.StorageStateOptions().setPath(Path.of(target)));
        }
    }

    private static Pattern route(String path, String suffix) {
        StringBuilder escaped = new StringBuilder("^");
        for (char character : url(path).toCharArray()) {
            if ("\\.^$|?*+()[]{}".indexOf(character) >= 0) {
                escaped.append('\\');
            }
            escaped.append(character);
        }
        return Pattern.compile(escaped + suffix);
    }

    public static void assertDashboard(Page page) {
        assertThat(page).hasURL(route("/dashboard", "(?:/[^?#]*)?(?:[?#].*)?$"));
        assertThat(page.getByRole(AriaRole.BUTTON, new Page.GetByRoleOptions()
                .setName("Clients").setExact(true))).isVisible();
    }
}
