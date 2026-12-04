package base;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.Paths;
import org.testng.annotations.BeforeMethod;
import com.microsoft.playwright.Browser;
//import com.microsoft.playwright.BrowserContext;
public class AuthenticatedBaseTest extends BaseTest {
    @BeforeMethod
    public void loadAuthenticatedState() {
        Path authFile = Paths.get(
            "playwright/.auth/grants-state.json"
        );
        if (!Files.exists(authFile)) {
            throw new RuntimeException(
                "Authentication state missing. Run AuthSetup first."
            );
        }
        context.close();
        context = browser.newContext(
            new Browser.NewContextOptions()
                .setStorageStatePath(authFile)
        );
        page = context.newPage();
    }
}
