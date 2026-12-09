package tests;

import base.*;
import com.google.gson.*;
import com.microsoft.playwright.*;
import java.lang.reflect.*;
import java.util.*;
import org.testng.ITestResult;
import org.testng.annotations.*;

/** Owns one Chrome for this agent window. Only explicit authentication signs in. */
public class AgentSessionTest extends ReportSessionTest {
    private boolean signedIn;
    private final List<Map<String, Object>> results = new ArrayList<>();
    private final Set<String> actionProperties = new HashSet<>();

    @Override @Test
    public void serve() throws Exception { super.serve(); }

    @Override @BeforeMethod
    public void signInForThisCheck() { /* AuthSetup is the first explicit command. */ }

    @Override protected Object commandResults() { return results; }
    @Override protected boolean commandPassed() { return results.stream().allMatch(item -> item.get("status").equals("PASS")); }

    @Override protected void prepareCommand(JsonObject command) {
        actionProperties.forEach(System::clearProperty);
        actionProperties.clear();
        if (command.has("properties")) actionProperties.addAll(command.getAsJsonObject("properties").keySet());
        System.getProperties().stringPropertyNames().stream().filter(key -> key.startsWith("qa.action."))
                .toList().forEach(System::clearProperty);
        if (command.has("action_env")) command.getAsJsonObject("action_env").entrySet().forEach(entry ->
                System.setProperty("qa.action." + entry.getKey(), entry.getValue().getAsString()));
        if (command.has("credentials")) QaEnvironment.useCredentials(command.getAsJsonObject("credentials"));
        results.clear();
    }

    @Override protected void dispatchCommand(JsonObject command) throws Exception {
        String name = command.get("method").getAsString();
        String className = command.has("class") ? command.get("class").getAsString() : "tests.ReportActionsTest";
        boolean login = (className.equals("tests.AuthSetup") && name.equals("saveLoginState"))
                || (className.equals("tests.LoginTest") && name.equals("validLogin"));
        if (!browser.isConnected() || page.isClosed()) {
            if (!login) throw new IllegalStateException("QA_AGENT_BROWSER_CLOSED");
            if (!browser.isConnected()) browser = playwright.chromium().launch(browserOptions());
            else context.close();
            context = browser.newContext(new Browser.NewContextOptions().setTimezoneId("UTC"));
            page = context.newPage();
            signedIn = false;
        }
        boolean entry = Set.of("tests.LoginTest", "tests.ForgotTest", "tests.AgentRecoveryTest").contains(className);
        if (!login && !entry && !signedIn) throw new IllegalStateException("QA_AGENT_SIGN_IN_REQUIRED");
        if (command.has("mode") && command.get("mode").getAsString().equals("report")) {
            super.dispatchCommand(command);
            results.add(Map.of("status", "PASS"));
            return;
        }
        resetReportSelection();
        if (!className.startsWith("tests.")) throw new IllegalArgumentException("Unknown agent action class.");
        Class<?> type = Class.forName(className);
        if (!BaseTest.class.isAssignableFrom(type)) throw new IllegalArgumentException("The action must use the agent's browser.");
        Method method = Arrays.stream(type.getMethods()).filter(m -> m.getName().equals(name) && m.isAnnotationPresent(Test.class))
                .findFirst().orElseThrow(() -> new IllegalArgumentException("Unknown agent action."));
        Test annotation = method.getAnnotation(Test.class);
        BaseTest action = (BaseTest) type.getConstructor().newInstance();
        Object[][] parameters = new Object[][] {new Object[0]};
        if (!annotation.dataProvider().isBlank()) {
            Method provider = Arrays.stream(type.getMethods()).filter(m -> m.isAnnotationPresent(DataProvider.class))
                    .filter(m -> m.getName().equals(annotation.dataProvider()) || m.getAnnotation(DataProvider.class).name().equals(annotation.dataProvider()))
                    .findFirst().orElseThrow();
            parameters = (Object[][]) provider.invoke(action);
        }
        // Sign-in diagnostics use an empty temporary tab/context in the same Chrome.
        boolean authEntry = UnauthenticatedBaseTest.class.isAssignableFrom(type);
        boolean fresh = authEntry && !login;
        if (login && (signedIn || authEntry)) {
            BrowserContext previous = context;
            context = browser.newContext(new Browser.NewContextOptions().setTimezoneId("UTC"));
            page = context.newPage();
            previous.close();
            signedIn = false;
        }
        BrowserContext diagnostic = fresh ? browser.newContext(new Browser.NewContextOptions().setTimezoneId("UTC")) : null;
        Page actionPage = fresh ? diagnostic.newPage() : page;
        action.useSession(this, fresh ? diagnostic : context, actionPage, name);
        try {
            for (int repeat = 0; repeat < annotation.invocationCount(); repeat++) for (Object[] values : parameters) {
                Throwable error = null;
                try {
                    if (authEntry) ((UnauthenticatedBaseTest) action).requireFreshBrowser();
                    method.invoke(action, values);
                    if (login) signedIn = true;
                    if (className.equals("tests.SignOutTest")) signedIn = false;
                    if (!fresh) QaEnvironment.saveAuthentication(context);
                    String loginOutput = System.getProperty("qa.agent.auth.output");
                    if (login && loginOutput != null) context.storageState(new BrowserContext.StorageStateOptions().setPath(java.nio.file.Path.of(loginOutput)));
                } catch (Throwable failure) { error = unwrap(failure); }
                final Throwable captured = error;
                ITestResult result = (ITestResult) Proxy.newProxyInstance(ITestResult.class.getClassLoader(), new Class<?>[]{ITestResult.class},
                    (proxy, called, args) -> switch (called.getName()) {
                        case "getStatus" -> captured == null ? ITestResult.SUCCESS : ITestResult.FAILURE;
                        case "getThrowable" -> captured;
                        case "getName" -> name;
                        default -> throw new UnsupportedOperationException(called.getName());
                    });
                try {
                    for (Method hook : type.getMethods()) if (hook.isAnnotationPresent(AfterMethod.class) && !hook.getDeclaringClass().getName().startsWith("base."))
                        hook.invoke(action, hook.getParameterCount() == 0 ? new Object[0] : new Object[]{result});
                } catch (Throwable failure) {
                    if (error == null) error = unwrap(failure); else error.addSuppressed(unwrap(failure));
                }
                try { action.finishSessionAction(name, error); }
                catch (Throwable failure) { if (error == null) error = unwrap(failure); }
                if (error == null) results.add(Map.of("status", "PASS"));
                else results.add(Map.of("status", "FAIL", "error", Map.of("class", error.getClass().getName(), "message", safeMessage(error))));
            }
        } finally {
            if (diagnostic != null) { diagnostic.close(); if (!page.isClosed()) page.bringToFront(); }
        }
    }

    private static Throwable unwrap(Throwable error) {
        return error instanceof InvocationTargetException && error.getCause() != null ? error.getCause() : error;
    }
    private static String safeMessage(Throwable error) {
        String message = error.getMessage() == null ? "The action stopped." : error.getMessage();
        for (String key : List.of("GRANTS_EMAIL", "GRANTS_PASSWORD")) message = message.replace(QaEnvironment.credential(key), "[redacted]");
        return message;
    }
}
