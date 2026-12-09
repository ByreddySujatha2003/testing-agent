package tests;

import base.BaseTest;
import base.QaEnvironment;
import com.google.gson.Gson;
import com.google.gson.JsonObject;
import com.microsoft.playwright.*;
import com.microsoft.playwright.options.AriaRole;
import java.util.ArrayList;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Map;
import base.AgentInput;
import java.util.Set;
import java.util.regex.Pattern;
import org.testng.annotations.Test;
import pages.LoginPage;
import pages.UpdatePasswordPage;

public class AgentPasswordChangeTest extends BaseTest {
    private java.util.function.Consumer<Response> responseListener;
    private boolean submitted;
    private boolean succeeded;
    private String responseMessage = "";
    private List<String> apiMessages = List.of();
    private String operation = "read-account";
    private String diagnostic = "";
    private boolean applicationSuccessVisible;

    private void event(String phase, String message, List<String> validation) {
        System.out.println("QA_RECOVERY_EVENT " + new Gson().toJson(Map.of(
                "phase", phase, "message", message, "can_request", false,
                "otp_sent", false, "validation_messages", validation, "diagnostic", diagnostic,
                "application_success_visible", applicationSuccessVisible)));
        System.out.flush();
    }

    private List<String> validation() {
        String selectors = "[data-slot='form-message'], [id$='-error'], [id$='-form-item-message'], "
                + ".text-destructive, .text-red-500, .text-red-600, .text-red-700, "
                + "[data-sonner-toast][data-type='error'] [data-title], "
                + "[data-sonner-toast][data-type='error'] [data-description], [role='alert']";
        LinkedHashSet<String> messages = new LinkedHashSet<>();
        for (Locator error : page.locator(selectors).all()) {
            if (!error.isVisible() || error.locator(selectors).count() > 0) continue;
            if (Boolean.TRUE.equals(error.evaluate("node => Boolean(node.closest('[data-sonner-toast][data-type=success]'))"))) continue;
            String text = error.innerText().strip();
            if (!text.isEmpty()) messages.add(text);
        }
        for (Locator input : page.locator("#currentPassword, #newPassword, #confirmPassword").all()) {
            String text = (String) input.evaluate("input => input.validationMessage");
            if (text != null && !text.isEmpty()) messages.add(text);
        }
        return new ArrayList<>(messages);
    }

    private boolean successNotificationVisible() {
        if (page.getByText(Pattern.compile("^password (?:changed|updated) successfully\\.?$", Pattern.CASE_INSENSITIVE))
                .first().isVisible()) return true;
        return !responseMessage.isBlank() && page.getByText(responseMessage,
                new Page.GetByTextOptions().setExact(true)).first().isVisible();
    }

    @Test
    public void changePassword() {
        try {
            JsonObject account = AgentInput.next();
            if (account == null) return;
            String email = account.remove("email").getAsString();
            String loginPassword = account.remove("password").getAsString();
            operation = "sign-in";
            if (!Boolean.getBoolean("qa.agent.session")) {
                new LoginPage(page).login(email, loginPassword);
                QaEnvironment.assertDashboard(page);
            }
            loginPassword = null;
            account = null;
            operation = "open-password-settings";
            new UpdatePasswordPage(page).openUpdatePasswordPaath();
            operation = "await-password-form";
            page.locator("#currentPassword").waitFor();

            responseListener = response -> {
                String path = java.net.URI.create(response.url()).getPath().toLowerCase();
                if (!operation.equals("submit-password-change") || !path.contains("password")
                        || !Set.of("POST", "PUT", "PATCH").contains(response.request().method())) return;
                try {
                    JsonObject body = new Gson().fromJson(response.text(), JsonObject.class);
                    succeeded = response.ok() && body.has("success") && body.get("success").getAsBoolean();
                    responseMessage = body.has("message") ? body.get("message").getAsString() : "";
                    if (!succeeded && !responseMessage.isBlank()) apiMessages = List.of(responseMessage);
                } catch (RuntimeException ignored) {}
                submitted = true;
            };
            page.onResponse(responseListener);
            event("password", "Enter your current password, new password, and confirmation.", List.of());
            JsonObject command;
            while ((command = AgentInput.next()) != null) {
                String action = command.get("action").getAsString();
                if (action.equals("cancel")) return;
                if (!action.equals("reset")) continue;
                String currentPassword = command.has("current_password")
                        ? command.remove("current_password").getAsString() : "";
                String password = command.remove("password").getAsString();
                String confirm = command.remove("confirm").getAsString();
                operation = "fill-password-fields";
                page.locator("#currentPassword").fill(currentPassword);
                page.locator("#newPassword").fill(password);
                page.locator("#confirmPassword").fill(confirm);
                page.locator("#confirmPassword").blur();
                command = null;
                currentPassword = null;
                password = null;
                confirm = null;
                submitted = false;
                succeeded = false;
                responseMessage = "";
                apiMessages = List.of();
                applicationSuccessVisible = false;
                Locator save = page.getByRole(AriaRole.BUTTON,
                        new Page.GetByRoleOptions().setName("Update Password").setExact(true));
                List<String> previousValidation = validation();
                operation = "submit-password-change";
                if (save.isEnabled()) new UpdatePasswordPage(page).updatePassButton();
                try {
                    page.waitForCondition(() -> succeeded || submitted
                            || validation().stream().anyMatch(message -> !previousValidation.contains(message)),
                            new Page.WaitForConditionOptions().setTimeout(15000));
                } catch (TimeoutError ignored) {}
                if (succeeded) {
                    operation = "await-success-notification";
                    try {
                        page.waitForCondition(this::successNotificationVisible,
                                new Page.WaitForConditionOptions().setTimeout(5000));
                        applicationSuccessVisible = true;
                    } catch (PlaywrightException ignored) {
                        // The confirmed API update still succeeds if its notification cannot be read.
                    }
                    event("done", responseMessage.isBlank() ? "Password changed successfully." : responseMessage, List.of());
                    return;
                }
                if (!apiMessages.isEmpty() && validation().isEmpty()) {
                    try {
                        page.waitForCondition(() -> !validation().isEmpty(),
                                new Page.WaitForConditionOptions().setTimeout(1500));
                    } catch (TimeoutError ignored) {}
                }
                List<String> errors = validation().stream()
                        .filter(message -> !previousValidation.contains(message)).toList();
                if (errors.isEmpty()) errors = apiMessages;
                if (errors.isEmpty()) errors = validation();
                event("password", errors.isEmpty()
                        ? "Grants did not return a password-update result or a validation message."
                        : String.join("\n", errors), errors);
            }
        } catch (Throwable error) {
            diagnostic = operation + ":" + error.getClass().getSimpleName();
            // Keep account credentials and private form values out of reports and chat.
            event("error", "The password-change browser could not continue. Start the action again.", List.of());
        } finally {
            if (responseListener != null) page.offResponse(responseListener);
            try { page.locator("input").evaluateAll("inputs => inputs.forEach(input => { input.value = ''; })"); }
            catch (Throwable ignored) {}
        }
    }
}
