package tests;

import base.UnauthenticatedBaseTest;
import base.QaEnvironment;
import com.google.gson.Gson;
import com.google.gson.JsonObject;
import com.microsoft.playwright.*;
import com.microsoft.playwright.options.AriaRole;
import java.net.URLEncoder;
import java.nio.charset.StandardCharsets;
import java.util.Map;
import java.util.List;
import java.util.ArrayList;
import java.util.LinkedHashSet;
import java.util.Scanner;
import java.util.concurrent.LinkedBlockingQueue;
import java.util.regex.Pattern;
import org.testng.annotations.Test;
import pages.ForgotPage;

public class AgentRecoveryTest extends UnauthenticatedBaseTest {
    private String phase = "opening";
    private String stage = "request";
    private boolean canRequest;
    private boolean responded;
    private boolean rateLimited;
    private boolean resetSucceeded;
    private String resetToken;
    private Boolean verificationSucceeded;
    private String verificationMessage = "";
    private long verificationId;
    private boolean otpSent;
    private boolean requestSucceeded;
    private String operation = "";
    private String diagnostic = "";
    private long requestReadyAt;
    private List<String> validationMessages = List.of();
    private List<String> apiValidationMessages = List.of();

    private void event(String next, String message, boolean ready) {
        phase = next;
        canRequest = ready;
        System.out.println("QA_RECOVERY_EVENT " + new Gson().toJson(
                Map.of("phase", next, "message", message, "can_request", ready, "otp_sent", otpSent,
                       "diagnostic", diagnostic, "validation_messages", validationMessages,
                       "verification_id", verificationId)));
        System.out.flush();
    }

    private Locator otp() { return page.locator("#password-reset-otp, input[name='otp']").first(); }
    private Locator requestButton() {
        return page.getByRole(AriaRole.BUTTON, new Page.GetByRoleOptions().setName(Pattern.compile("^(Submit|Sending\\.\\.\\.)$")));
    }
    private Locator resendButton() {
        return page.getByRole(AriaRole.BUTTON, new Page.GetByRoleOptions().setName(Pattern.compile("^Resend OTP")));
    }
    private boolean passwordPage() {
        return page.locator("#new-password").isVisible();
    }
    private boolean enabled(Locator locator) {
        return locator.count() > 0 && locator.isVisible() && locator.isEnabled();
    }

    private List<String> displayedPasswordValidation() {
        String selectors = "[data-slot='form-message'], [id$='-error'], [id$='-form-item-message'], "
                + ".text-destructive, .text-red-500, .text-red-600, .text-red-700, "
                + "[data-sonner-toast][data-type='error'] [data-title], "
                + "[data-sonner-toast][data-type='error'] [data-description], [role='alert']";
        LinkedHashSet<String> messages = new LinkedHashSet<>();
        for (Locator error : page.locator(selectors).all()) {
            if (!error.isVisible() || error.locator(selectors).count() > 0) continue;
            String text = error.innerText().strip();
            if (!text.isEmpty()) messages.add(text);
        }
        for (Locator input : page.locator("#new-password, #confirm-password, input[autocomplete='new-password']").all()) {
            String text = (String) input.evaluate("input => input.validationMessage");
            if (text != null && !text.isEmpty()) messages.add(text);
        }
        return new ArrayList<>(messages);
    }

    private void collectApiValidation(com.google.gson.JsonElement value, List<String> messages) {
        if (value == null || value.isJsonNull()) return;
        if (value.isJsonPrimitive() && value.getAsJsonPrimitive().isString()) {
            if (!value.getAsString().isBlank()) messages.add(value.getAsString());
        } else if (value.isJsonArray()) {
            for (com.google.gson.JsonElement item : value.getAsJsonArray()) collectApiValidation(item, messages);
        } else if (value.isJsonObject()) {
            for (Map.Entry<String, com.google.gson.JsonElement> entry : value.getAsJsonObject().entrySet()) {
                collectApiValidation(entry.getValue(), messages);
            }
        }
    }

    private boolean resetPassword(ForgotPage forgot, JsonObject command) {
        stage = "password";
        String password = command.remove("password").getAsString();
        String confirm = command.remove("confirm").getAsString();
        forgot.newPassswordField(password);
        forgot.confirmPassswordField(confirm);
        password = null;
        confirm = null;
        page.getByLabel(Pattern.compile("^Confirm (?:New )?Password")).blur();
        resetSucceeded = false;
        responded = false;
        validationMessages = List.of();
        apiValidationMessages = List.of();
        Locator reset = page.getByRole(AriaRole.BUTTON,
                new Page.GetByRoleOptions().setName("Reset Password").setExact(true));
        if (reset.isEnabled()) forgot.resetPasswordButton();
        try {
            page.waitForCondition(() -> resetSucceeded || !displayedPasswordValidation().isEmpty()
                    || (responded && !apiValidationMessages.isEmpty()),
                    new Page.WaitForConditionOptions().setTimeout(15000));
        } catch (TimeoutError ignored) {}
        if (!resetSucceeded && !apiValidationMessages.isEmpty() && displayedPasswordValidation().isEmpty()) {
            try {
                page.waitForCondition(() -> !displayedPasswordValidation().isEmpty(),
                        new Page.WaitForConditionOptions().setTimeout(1500));
            } catch (TimeoutError ignored) {}
        }
        if (resetSucceeded) {
            event("done", "Password reset successfully.", false);
            return true;
        }
        validationMessages = displayedPasswordValidation();
        if (validationMessages.isEmpty()) validationMessages = apiValidationMessages;
        if (!validationMessages.isEmpty()) {
            event("password", String.join("\n", validationMessages), false);
        } else {
            event("password", "Grants did not return a password-reset result or a validation message.", false);
        }
        return false;
    }

    private void request(ForgotPage forgot, boolean resend) {
        stage = "request";
        responded = false;
        rateLimited = false;
        otpSent = false;
        requestSucceeded = false;
        if (resend) {
            if (!enabled(resendButton())) {
                event("otp", "Wait before requesting another OTP.", false);
                return;
            }
            forgot.waitForResendOTPEnabled();
        } else {
            forgot.clickSubmit();
        }
        try {
            page.waitForCondition(() -> responded || otp().isVisible(), new Page.WaitForConditionOptions().setTimeout(20000));
            if (!resend && !rateLimited) {
                page.waitForCondition(() -> otp().isVisible(), new Page.WaitForConditionOptions().setTimeout(10000));
            }
        } catch (TimeoutError ignored) {}
        if (rateLimited && !resend) {
            event("cooldown", "Wait before requesting another OTP.", false);
        } else if (otp().isVisible()) {
            // Let the application update its resend countdown after the response.
            page.waitForTimeout(200);
            String email = URLEncoder.encode(QaEnvironment.actionValue("QA_RECOVERY_EMAIL", null), StandardCharsets.UTF_8);
            page.navigate(QaEnvironment.url("/forgot-password/verify-otp/?email=" + email));
            otp().waitFor(new Locator.WaitForOptions().setTimeout(20000));
            otpSent = requestSucceeded;
            event("otp", rateLimited ? "Wait before requesting another OTP." : requestSucceeded ? "" : "The OTP request did not succeed. Request another OTP when available.", enabled(resendButton()));
        } else {
            event("ready", "The OTP could not be sent. Check your connection and request it again.", true);
        }
    }

    private void passwordReady() {
        otpSent = false;
        resetToken = null;
        event("password", "OTP verified. Enter and confirm your new password.", false);
    }

    private void verifyOtp(JsonObject command) {
        stage = "verify";
        verificationId = command.get("verification_id").getAsLong();
        verificationSucceeded = null;
        verificationMessage = "";
        resetToken = null;
        diagnostic = "";
        try {
            operation = "fill-code";
            otp().fill(command.remove("otp").getAsString());
            operation = "click-verify";
            page.getByRole(AriaRole.BUTTON, new Page.GetByRoleOptions().setName("Verify OTP").setExact(true)).click();
            operation = "wait-verification-response";
            try {
                page.waitForCondition(() -> verificationSucceeded != null || passwordPage(),
                        new Page.WaitForConditionOptions().setTimeout(30000));
            } catch (TimeoutError ignored) {}
            if (passwordPage()) {
                passwordReady();
            } else if (Boolean.TRUE.equals(verificationSucceeded)) {
                // Acceptance consumes the code even when the application's redirect is slow.
                otpSent = false;
                operation = "await-password-form";
                try {
                    page.waitForCondition(this::passwordPage, new Page.WaitForConditionOptions().setTimeout(10000));
                } catch (TimeoutError ignored) {}
                if (!passwordPage() && resetToken != null) {
                    String email = URLEncoder.encode(QaEnvironment.actionValue("QA_RECOVERY_EMAIL", null), StandardCharsets.UTF_8);
                    String token = URLEncoder.encode(resetToken, StandardCharsets.UTF_8);
                    operation = "open-reset";
                    page.navigate(QaEnvironment.url("/forgot-password/reset/?email=" + email + "&token=" + token));
                    resetToken = null;
                    page.locator("#new-password").waitFor(new Locator.WaitForOptions().setTimeout(20000));
                }
                if (passwordPage()) passwordReady();
                else event("error", "Grants accepted the OTP, but the password form did not open. Start a new recovery request.", false);
            } else if (Boolean.FALSE.equals(verificationSucceeded)) {
                if (otp().isVisible()) otp().fill("");
                event("otp", verificationMessage.isBlank() ? "Grants rejected the OTP verification request." : verificationMessage,
                        enabled(resendButton()));
            } else {
                event("error", "Grants did not complete OTP verification. Start a new recovery request.", false);
            }
        } catch (PlaywrightException error) {
            diagnostic = operation + ":" + error.getClass().getSimpleName();
            if (passwordPage()) passwordReady();
            else event("error", Boolean.TRUE.equals(verificationSucceeded)
                    ? "Grants accepted the OTP, but the password form did not open. Start a new recovery request."
                    : "OTP verification could not complete. Start a new recovery request.", false);
        }
    }

    @Test
    public void recoverPassword() {
        try {
            page.route("**/*", route -> {
                String endpoint = java.net.URI.create(route.request().url()).getPath();
                if (!route.request().method().equals("POST") || !Pattern.compile("/auth/forgot-password/(send-otp|verify-otp|reset)/?$").matcher(endpoint).find()) {
                    route.resume();
                    return;
                }
                APIResponse response = route.fetch();
                try {
                    JsonObject body = new Gson().fromJson(response.text(), JsonObject.class);
                    String message = body.has("message") ? body.get("message").getAsString() : "";
                    rateLimited = response.status() == 429 || Pattern.compile("(?i)please wait|wait before|too many|rate.limit").matcher(message).find();
                    if (rateLimited) {
                        int seconds = 60;
                        if (body.has("data") && body.get("data").isJsonObject()
                                && body.getAsJsonObject("data").has("retry_after_seconds")) {
                            seconds = body.getAsJsonObject("data").get("retry_after_seconds").getAsInt();
                        }
                        requestReadyAt = System.currentTimeMillis() + Math.max(1, Math.min(seconds, 900)) * 1000L;
                    }
                    boolean verifying = endpoint.matches(".*/verify-otp/?$");
                    boolean resetting = endpoint.matches(".*/reset/?$");
                    boolean sending = endpoint.matches(".*/send-otp/?$");
                    if (verifying) {
                        verificationSucceeded = response.ok() && body.has("success") && body.get("success").getAsBoolean();
                        verificationMessage = message;
                        if (Boolean.TRUE.equals(verificationSucceeded) && body.has("data") && body.get("data").isJsonObject()
                                && body.getAsJsonObject("data").has("reset_token")) {
                            resetToken = body.getAsJsonObject("data").get("reset_token").getAsString();
                        }
                    }
                    if (resetting && stage.equals("password")) {
                        resetSucceeded = body.has("success") && body.get("success").getAsBoolean();
                        if (!resetSucceeded) {
                            List<String> errors = new ArrayList<>();
                            collectApiValidation(body.get("errors"), errors);
                            if (errors.isEmpty() && !message.isBlank()) errors.add(message);
                            apiValidationMessages = new ArrayList<>(new LinkedHashSet<>(errors));
                        }
                    }
                    if (sending) requestSucceeded = body.has("success") && body.get("success").getAsBoolean();
                    if ((stage.equals("request") && sending) || (stage.equals("password") && resetting)) responded = true;
                } catch (RuntimeException ignored) {
                } finally {
                    route.fulfill(new Route.FulfillOptions().setResponse(response));
                    response.dispose();
                }
            });
            QaEnvironment.openForgotPassword(page);
            ForgotPage forgot = new ForgotPage(page);
            forgot.enterEmail(QaEnvironment.actionValue("QA_RECOVERY_EMAIL", null));
            request(forgot, false);
            LinkedBlockingQueue<JsonObject> commands = new LinkedBlockingQueue<>();
            Thread input = new Thread(() -> {
                Scanner scanner = new Scanner(System.in);
                while (scanner.hasNextLine()) {
                    try { commands.add(new Gson().fromJson(scanner.nextLine(), JsonObject.class)); }
                    catch (RuntimeException ignored) {}
                }
                commands.add(new Gson().fromJson("{\"action\":\"cancel\"}", JsonObject.class));
            });
            input.setDaemon(true);
            if (!Boolean.getBoolean("qa.agent.session")) input.start();
            while (!page.isClosed()) {
                // Pump Playwright events while the agent waits for private user input.
                page.waitForTimeout(200);
                if (phase.equals("cooldown") && System.currentTimeMillis() >= requestReadyAt && enabled(requestButton())) {
                    event("ready", "You can request another OTP now.", true);
                } else if (phase.equals("otp") && !canRequest && System.currentTimeMillis() >= requestReadyAt && enabled(resendButton())) {
                    event("otp", "", true);
                }
                JsonObject command = Boolean.getBoolean("qa.agent.session") ? base.AgentInput.poll() : commands.poll();
                if (command == null) continue;
                String action = command.get("action").getAsString();
                if (action.equals("cancel")) return;
                if (action.equals("request") && phase.equals("ready")) {
                    request(forgot, false);
                } else if (action.equals("resend") && phase.equals("otp")) {
                    request(forgot, true);
                } else if (action.equals("otp") && phase.equals("otp") && otpSent) {
                    verifyOtp(command);
                    if (phase.equals("error")) return;
                } else if (action.equals("reset") && phase.equals("password")) {
                    if (resetPassword(forgot, command)) return;
                }
            }
        } catch (Throwable error) {
            // Never include exception text, URLs with reset tokens, or entered secrets.
            event("error", "The recovery session could not continue. Request a fresh OTP.", false);
        } finally {
            resetToken = null;
            try { page.locator("input").evaluateAll("els => els.forEach(el => { el.value = ''; })"); }
            catch (Throwable ignored) {}
        }
    }
}
