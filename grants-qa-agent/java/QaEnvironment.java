package base;

import static com.microsoft.playwright.assertions.PlaywrightAssertions.assertThat;

import com.microsoft.playwright.Page;
import com.microsoft.playwright.options.AriaRole;
import java.util.regex.Pattern;

public final class QaEnvironment {
    private QaEnvironment() {}

    public static String url(String path) {
        String origin = System.getenv("GRANTS_URL");
        if (origin == null || origin.isBlank()) {
            throw new IllegalStateException("GRANTS_URL is required.");
        }
        return origin + path;
    }

    public static String credential(String name) {
        String value = System.getenv(name);
        if (value == null || value.isBlank()) {
            throw new IllegalStateException("QA credentials are missing for login.");
        }
        return value;
    }

    public static void assertDashboard(Page page) {
        StringBuilder escaped = new StringBuilder("^");
        for (char character : url("/dashboard").toCharArray()) {
            if ("\\.^$|?*+()[]{}".indexOf(character) >= 0) {
                escaped.append('\\');
            }
            escaped.append(character);
        }
        Pattern dashboard = Pattern.compile(escaped + "(?:/[^?#]*)?(?:[?#].*)?$");
        assertThat(page).hasURL(dashboard);
        assertThat(page.getByRole(AriaRole.BUTTON, new Page.GetByRoleOptions()
                .setName("Clients").setExact(true))).isVisible();
    }
}
