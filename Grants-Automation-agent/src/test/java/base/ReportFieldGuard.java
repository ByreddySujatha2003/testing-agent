package base;

import com.microsoft.playwright.*;
import com.microsoft.playwright.options.AriaRole;
import java.math.BigDecimal;
import java.time.LocalDate;
import java.util.*;
import org.testng.Assert;
import static com.microsoft.playwright.assertions.PlaywrightAssertions.assertThat;

/** Wait for lazy section controls, rescan after changes, and verify persisted values. */
public final class ReportFieldGuard {
    private static final String EDITABLE = "input:visible:enabled:not([readonly]):not([type='hidden']):not([type='file']):not([type='button']):not([type='submit']), textarea:visible:enabled:not([readonly]), select:visible:enabled";
    private final Page page;
    public ReportFieldGuard(Page page) { this.page = page; }
    public record Field(String selector, int index, String kind, String value) {}
    private static final java.util.regex.Pattern BASELINE_PERIOD = java.util.regex.Pattern.compile(
            "^(baseline-(?:(?:milestone|network|workforce)-[0-9]+-period-|indicator-[0-9]+-[0-9]+-))([0-9]+)$");

    private Map<String, SortedMap<Integer, Locator>> baselineRows() {
        Map<String, SortedMap<Integer, Locator>> rows = new LinkedHashMap<>();
        for (Locator field : page.locator("input[id^='baseline-']:visible:enabled:not([readonly])").all()) {
            var match = BASELINE_PERIOD.matcher(field.getAttribute("id"));
            if (match.matches()) rows.computeIfAbsent(match.group(1), key -> new TreeMap<>())
                    .put(Integer.parseInt(match.group(2)), field);
        }
        return rows;
    }

    private boolean ascendingBaselineRow(Collection<Locator> row) {
        BigDecimal previous = BigDecimal.valueOf(-1);
        for (Locator field : row) {
            try {
                BigDecimal value = new BigDecimal(field.inputValue());
                if (value.signum() < 0 || value.compareTo(previous) <= 0) return false;
                previous = value;
            } catch (NumberFormatException error) { return false; }
        }
        return previous.compareTo(BigDecimal.valueOf(100)) == 0;
    }

    private void fillBaselineRows(boolean overwrite) {
        int[] progression = {10, 20, 30, 40, 50, 60, 70, 80, 85, 90, 95, 100};
        for (SortedMap<Integer, Locator> columns : baselineRows().values()) {
            if (!overwrite && ascendingBaselineRow(columns.values())) continue;
            int count = columns.size(), index = 0;
            if (count > 100) throw new IllegalStateException("QA_BASELINE_PERIOD_RANGE_UNAVAILABLE");
            for (Locator field : columns.values()) {
                int value = index == count - 1 ? 100 : count <= progression.length
                        ? progression[index] : 100 * (index + 1) / count;
                String entered = Integer.toString(value);
                if (!field.inputValue().equals(entered)) { field.fill(entered); field.blur(); }
                index++;
            }
        }
    }

    private static String quoted(String value) {
        return "\"" + value.replace("\\", "\\\\").replace("\"", "\\\"") + "\"";
    }
    private String identity(Locator field) {
        String tag = field.evaluate("e=>e.tagName.toLowerCase()").toString();
        for (String attribute : List.of("id", "aria-label", "name", "placeholder")) {
            String value = field.getAttribute(attribute);
            if (value != null && !value.isBlank()) {
                String selector = tag + "[" + attribute + "=" + quoted(value) + "]:visible:enabled:not([readonly])";
                if ("radio".equals(field.getAttribute("type"))) selector += "[value=" + quoted(field.inputValue()) + "]";
                return selector;
            }
        }
        String type = field.getAttribute("type");
        return tag + (tag.equals("button") ? "[aria-haspopup='dialog']" : (type == null ? "" : "[type=" + quoted(type) + "]")) + ":visible:enabled:not([readonly])";
    }
    private boolean loading() {
        return page.getByText(java.util.regex.Pattern.compile("^loading[ .…].*", java.util.regex.Pattern.CASE_INSENSITIVE))
                .and(page.locator(":visible")).count() > 0;
    }
    private boolean numeric(Locator field) {
        String type = Objects.toString(field.getAttribute("type"), "");
        String mode = Objects.toString(field.getAttribute("inputmode"), "");
        String id = Objects.toString(field.getAttribute("id"), "");
        // Grants renders these numeric tables as text inputs and rejects nonnumeric text in React.
        return type.equals("number") || mode.equals("decimal") || mode.equals("numeric")
                || id.matches("baseline-(milestone|network|workforce)-[0-9]+-period-[0-9]+")
                || id.matches("baseline-indicator-[0-9]+-[0-9]+-[0-9]+");
    }
    public void ready(String section) {
        String anchor = switch (section) {
            case "Milestones" -> "input[id*='milestone']:visible";
            case "Network" -> "input[id*='network']:visible";
            case "Infrastructure" -> "input[id*='indicator']:visible";
            case "Workforce" -> "input[id*='workforce']:visible";
            case "Budget" -> "input[id^='budget-']:visible";
            case "Certification" -> "#certification-name-title:visible";
            case "BABA Addendum" -> "input[placeholder='e.g. Cisco']:visible";
            case "Report Details" -> "input[placeholder='12-3456789']:visible";
            case "Financial Transactions" -> "input[inputmode='decimal']:visible";
            case "Indirect Expense" -> "input[placeholder='0–100']:visible";
            case "Collaborators" -> "table:visible:has-text('Organization Name') tbody tr:has(td:nth-child(4))";
            case "Remarks & Attachments" -> "#remarks-attachments-upload";
            case "Addendum A", "Addendum B", "Addendum C" -> "input[aria-label^='Location ID, row']:visible";
            case "Annual Report" -> "textarea[placeholder='Enter your answer here (600 words or less)...']:visible";
            default -> EDITABLE;
        };
        page.waitForCondition(() -> !loading() && (page.locator(anchor).count() > 0
                || (section.equals("Collaborators") && page.getByText(java.util.regex.Pattern.compile("no collaborators", java.util.regex.Pattern.CASE_INSENSITIVE))
                    .and(page.locator(":visible")).count() > 0)),
                new Page.WaitForConditionOptions().setTimeout(15000));
        // Lazy responses can add controls after the first input has rendered.
        final String[] signature = {""};
        final long[] since = {System.nanoTime()};
        page.waitForCondition(() -> {
            if (loading()) { since[0] = System.nanoTime(); return false; }
            String next = page.locator(EDITABLE + ", button[aria-haspopup=dialog]:visible:enabled").evaluateAll("els=>JSON.stringify(els.map(e=>[e.tagName,e.id,e.name,e.getAttribute('aria-label'),e.getAttribute('placeholder')]))").toString();
            if (!next.equals(signature[0])) { signature[0] = next; since[0] = System.nanoTime(); }
            return System.nanoTime() - since[0] >= 700_000_000L;
        }, new Page.WaitForConditionOptions().setTimeout(15000));
    }
    private String sample(Locator field) {
        String tag = field.evaluate("e=>e.tagName.toLowerCase()").toString();
        String type = Objects.toString(field.getAttribute("type"), "");
        String hint = (Objects.toString(field.getAttribute("id"), "") + " "
                + Objects.toString(field.getAttribute("aria-label"), "") + " "
                + Objects.toString(field.getAttribute("placeholder"), "") + " "
                + Objects.toString(field.getAttribute("inputmode"), "")).toLowerCase();
        if (hint.contains("budget-")) return "0";
        if (tag.equals("textarea")) return "Sample progress narrative for this reporting period.";
        if (type.equals("date")) {
            LocalDate date = LocalDate.now();
            String min = field.getAttribute("min"), max = field.getAttribute("max");
            if (min != null && !min.isBlank() && date.isBefore(LocalDate.parse(min))) date = LocalDate.parse(min);
            if (max != null && !max.isBlank() && date.isAfter(LocalDate.parse(max))) date = LocalDate.parse(max);
            return date.toString();
        }
        if (type.equals("email") || hint.contains("email")) return "report@example.com";
        if (type.equals("tel") || hint.contains("telephone")) return "(202) 555-0140";
        if (hint.contains("12-3456789")) return "12-3456789";
        if (hint.contains("10-digit")) return "3234444243";
        if (hint.contains("zip")) return "20001";
        if (hint.contains("state")) return "DC";
        if (hint.contains("city")) return "Washington";
        if (hint.contains("address")) return "100 Example Street";
        if (hint.contains("census")) return "110010062001";
        if (numeric(field) || hint.matches(".*(numeric|decimal|percentage|indicator|amount|0.00|0.0|0–100|0-100).*")) {
            BigDecimal value = BigDecimal.TEN;
            String min = field.getAttribute("min"), max = field.getAttribute("max"), step = field.getAttribute("step");
            BigDecimal origin = min == null || min.isBlank() ? BigDecimal.ZERO : new BigDecimal(min);
            if (value.compareTo(origin) < 0) value = origin;
            if (max != null && !max.isBlank() && value.compareTo(new BigDecimal(max)) > 0) value = new BigDecimal(max);
            if (step != null && !step.isBlank() && !step.equals("any")) {
                BigDecimal increment = new BigDecimal(step);
                value = origin.add(value.subtract(origin).divideToIntegralValue(increment).multiply(increment));
            }
            return value.stripTrailingZeros().toPlainString();
        }
        String value = "Sample report value";
        String length = field.getAttribute("maxlength");
        if (length != null && Integer.parseInt(length) >= 0) value = value.substring(0, Math.min(value.length(), Integer.parseInt(length)));
        return value;
    }
    public LocalDate setDate(Locator button, LocalDate date) {
        return new DatePicker(page).set(button, date, null, null);
    }

    public void fill(String section, boolean overwrite) {
        ready(section);
        Set<String> written = new HashSet<>();
        // Resolve controls again after every pass: conditional fields and React rerenders change the DOM.
        for (int pass = 0; pass < 5; pass++) {
            fillBaselineRows(overwrite && pass == 0);
            Map<String, Integer> ordinals = new HashMap<>();
            for (Locator initial : page.locator(EDITABLE).all()) {
                String selector = identity(initial);
                int index = ordinals.merge(selector, 1, Integer::sum) - 1;
                Locator field = page.locator(selector).nth(index);
                if (BASELINE_PERIOD.matcher(Objects.toString(field.getAttribute("id"), "")).matches()) continue;
                String type = Objects.toString(field.getAttribute("type"), "");
                String key = selector + "/" + index;
                if (type.equals("radio")) {
                    String name = field.getAttribute("name");
                    String group = "input[type=radio][name=" + quoted(Objects.toString(name, "")) + "]:visible:enabled";
                    if (page.locator(group + ":checked").count() == 0) field.check();
                } else if (type.equals("checkbox")) {
                    // False is an explicit answer for optional/N/A toggles; required acknowledgements must be checked.
                    if (Boolean.TRUE.equals(field.evaluate("e=>e.required || e.getAttribute('aria-required')==='true'"))) field.check();
                } else if ("SELECT".equals(field.evaluate("e=>e.tagName"))) {
                    if (field.inputValue().isBlank() || field.locator("option:checked").innerText().matches("(?i)^(select|choose).*")) {
                        Locator option = field.locator("option:not([disabled]):not([hidden]):not([value=''])").first();
                        Assert.assertTrue(option.count() > 0, "No available choice for " + selector);
                        field.selectOption(option.getAttribute("value"));
                    }
                } else if (field.inputValue().isBlank() || (overwrite && !written.contains(key))) {
                    field.fill(sample(field));
                    field.blur();
                    written.add(key);
                }
            }
            List<Locator> calendars = page.locator("button[aria-haspopup='dialog']:visible:enabled").all();
            for (int dateIndex = 0; dateIndex < calendars.size(); dateIndex++) {
                Locator date = calendars.get(dateIndex);
                if (date.innerText().strip().matches("(?i).*(select date|mm/dd/yyyy).*$")) {
                    LocalDate preferred = LocalDate.now();
                    String year = System.getProperty("qa.report.YEAR", System.getenv().getOrDefault("QA_REPORT_YEAR", ""));
                    if (year.matches("[0-9]{4}") && Integer.parseInt(year) > preferred.getYear()) preferred = preferred.withYear(Integer.parseInt(year));
                    LocalDate earliest = null;
                    if (section.equals("Indirect Expense") && dateIndex % 2 == 1) {
                        String from = calendars.get(dateIndex - 1).innerText().strip();
                        earliest = LocalDate.parse(from, java.time.format.DateTimeFormatter.ofPattern("MM/dd/uuuu"));
                        if (preferred.isBefore(earliest)) preferred = earliest;
                    }
                    String label = Objects.toString(date.getAttribute("aria-label"), "");
                    if (label.startsWith("Deployed Date")) {
                        String ofsLabel = label.replace("Deployed Date", "Open For Sale (OFS) Date");
                        Locator ofs = page.locator("button[aria-label=" + quoted(ofsLabel) + "]");
                        if (ofs.count() == 1 && ofs.innerText().strip().matches("[0-9]{2}/[0-9]{2}/[0-9]{4}")) {
                            earliest = LocalDate.parse(ofs.innerText().strip(), java.time.format.DateTimeFormatter.ofPattern("MM/dd/uuuu"));
                            preferred = earliest.plusDays(7);
                        }
                    }
                    new DatePicker(page).set(date, preferred, earliest, null);
                }
            }
            ready(section);
            if (complete()) return;
        }
        throw new IllegalStateException("QA_REPORT_FIELDS_INCOMPLETE");
    }
    private boolean complete() {
        return baselineRows().values().stream().allMatch(row -> ascendingBaselineRow(row.values()))
                && page.locator("button[aria-haspopup=dialog]:visible:enabled").allInnerTexts().stream()
                .allMatch(value -> value.strip().matches("[0-9]{2}/[0-9]{2}/[0-9]{4}"))
                && Boolean.TRUE.equals(page.locator(EDITABLE).evaluateAll("""
            els=>els.every(e=>e.type==='checkbox' ? (!e.required || e.checked)
                : e.type==='radio' ? [...document.querySelectorAll('input[type=radio]')].some(r=>r.name===e.name&&r.checked)
                : String(e.value).trim()!=='' && (!e.validity || e.validity.valid))
            """));
    }
    public List<Field> snapshot() {
        List<Field> fields = new ArrayList<>();
        Map<String, Integer> ordinals = new HashMap<>();
        for (Locator field : page.locator(EDITABLE).all()) {
            String selector = identity(field);
            int index = ordinals.merge(selector, 1, Integer::sum) - 1;
            String type = Objects.toString(field.getAttribute("type"), "");
            String value = type.equals("radio") || type.equals("checkbox") ? Boolean.toString(field.isChecked()) : field.inputValue();
            String kind = numeric(field) && value.matches("-?[0-9]+(?:\\.[0-9]+)?") ? "decimal" : type;
            fields.add(new Field(selector, index, kind, value));
        }
        for (Locator button : page.locator("button[aria-haspopup='dialog']:visible:enabled").all()) {
            String selector = identity(button);
            int index = ordinals.merge(selector, 1, Integer::sum) - 1;
            String value = button.innerText().strip();
            Assert.assertFalse(value.matches("(?i).*(select date|mm/dd/yyyy).*"), "A report date was left empty.");
            fields.add(new Field(selector, index, "calendar", value));
        }
        return fields;
    }
    public void verify(List<Field> expected) {
        Assert.assertTrue(complete(), "A saved report field is empty or invalid.");
        for (Field field : expected) {
            Locator actual = page.locator(field.selector()).nth(field.index());
            if (field.kind().equals("radio") || field.kind().equals("checkbox")) {
                Assert.assertEquals(actual.isChecked(), Boolean.parseBoolean(field.value()), "Saved choice changed: " + field.selector());
            } else if (field.kind().equals("calendar")) {
                assertThat(actual).hasText(field.value());
            } else if (field.kind().equals("decimal")) {
                String value = actual.inputValue().replace(",", "").strip();
                Assert.assertFalse(value.isBlank(), "A saved numeric report field is empty: " + field.selector());
                try { Assert.assertEquals(new BigDecimal(value).compareTo(new BigDecimal(field.value())), 0,
                        "Saved numeric report value changed: " + field.selector()); }
                catch (NumberFormatException error) { Assert.fail("The saved numeric report value is invalid: " + field.selector()); }
            } else assertThat(actual).hasValue(field.value());
        }
    }
}
