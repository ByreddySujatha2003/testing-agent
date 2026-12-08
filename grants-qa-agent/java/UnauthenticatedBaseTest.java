package base;

import com.google.gson.JsonParser;
import org.testng.annotations.BeforeMethod;

public class UnauthenticatedBaseTest extends BaseTest {
    @BeforeMethod
    public final void requireFreshBrowser() {
        boolean hasOrigins = JsonParser.parseString(context.storageState()).getAsJsonObject()
                .getAsJsonArray("origins").size() > 0;
        if (!page.url().equals("about:blank") || !context.cookies().isEmpty() || hasOrigins
                || System.getProperty("qa.auth.file") != null
                || System.getProperty("qa.auth.output") != null) {
            throw new IllegalStateException("QA_AUTH_ENTRY_NOT_FRESH");
        }
        recordStep("Started sign-in or password recovery in an empty browser context.");
    }
}
