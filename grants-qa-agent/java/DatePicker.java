package base;

import com.microsoft.playwright.*;
import java.time.*;
import java.time.format.DateTimeFormatter;
import java.time.temporal.ChronoUnit;
import java.util.*;
import java.util.regex.Pattern;
import static com.microsoft.playwright.assertions.PlaywrightAssertions.assertThat;

/** Select an enabled calendar day within the field's application and relationship bounds. */
public final class DatePicker {
    private final Page page;
    private static final DateTimeFormatter DISPLAY = DateTimeFormatter.ofPattern("MM/dd/uuuu");
    public DatePicker(Page page) { this.page = page; }
    private Locator year(Locator calendar) { return calendar.getByLabel(Pattern.compile("^choose the year$", Pattern.CASE_INSENSITIVE)); }
    private Locator month(Locator calendar) { return calendar.getByLabel(Pattern.compile("^choose the month$", Pattern.CASE_INSENSITIVE)); }

    private LocalDate dayDate(Locator calendar, Locator day) {
        String raw = Objects.toString(day.getAttribute("data-day"), "");
        Locator cell = day.locator("xpath=ancestor::td[@data-day][1]");
        if (raw.isBlank() && cell.count() > 0) raw = cell.getAttribute("data-day");
        if (raw.matches("[0-9]{4}-[0-9]{2}-[0-9]{2}")) return LocalDate.parse(raw);
        String label = Objects.toString(day.getAttribute("aria-label"), "");
        String months = "January|February|March|April|May|June|July|August|September|October|November|December";
        var monthFirst = Pattern.compile("(?i)\\b(" + months + ")\\s+([0-9]{1,2})(?:st|nd|rd|th)?,?\\s+([0-9]{4})\\b").matcher(label);
        if (monthFirst.find()) return LocalDate.of(Integer.parseInt(monthFirst.group(3)),
                Month.valueOf(monthFirst.group(1).toUpperCase(Locale.ROOT)), Integer.parseInt(monthFirst.group(2)));
        var dayFirst = Pattern.compile("(?i)\\b([0-9]{1,2})(?:st|nd|rd|th)?\\s+(" + months + "),?\\s+([0-9]{4})\\b").matcher(label);
        if (dayFirst.find()) return LocalDate.of(Integer.parseInt(dayFirst.group(3)),
                Month.valueOf(dayFirst.group(2).toUpperCase(Locale.ROOT)), Integer.parseInt(dayFirst.group(1)));
        // Numeric data-day is locale-dependent. Read the displayed day and selected month/year instead.
        boolean outside = day.getAttribute("data-outside") != null
                || (cell.count() > 0 && cell.getAttribute("data-outside") != null);
        if (!outside && !raw.isBlank() && day.innerText().strip().matches("[0-9]{1,2}"))
            return LocalDate.of(Integer.parseInt(year(calendar).inputValue()),
                    Integer.parseInt(month(calendar).inputValue()) + 1, Integer.parseInt(day.innerText().strip()));
        return null;
    }

    public LocalDate select(Locator calendar, LocalDate preferred, LocalDate earliest, LocalDate latest) {
        if (earliest != null && latest != null && earliest.isAfter(latest)) throw unavailable();
        LocalDate target = preferred;
        if (earliest != null && target.isBefore(earliest)) target = earliest;
        if (latest != null && target.isAfter(latest)) target = latest;
        final LocalDate desired = target;
        List<YearMonth> candidates = new ArrayList<>();
        for (Locator option : year(calendar).locator("option:not([disabled])").all()) {
            int y = Integer.parseInt(option.evaluate("e=>e.value").toString());
            for (int m = 1; m <= 12; m++) {
                YearMonth value = YearMonth.of(y, m);
                if ((earliest == null || !value.atEndOfMonth().isBefore(earliest))
                        && (latest == null || !value.atDay(1).isAfter(latest))) candidates.add(value);
            }
        }
        candidates.sort(Comparator.comparingLong(value -> Math.abs(ChronoUnit.MONTHS.between(YearMonth.from(desired), value))));
        for (YearMonth candidate : candidates) {
            year(calendar).selectOption(Integer.toString(candidate.getYear()));
            String monthValue = Integer.toString(candidate.getMonthValue() - 1);
            if (month(calendar).locator("option[value='" + monthValue + "']:not([disabled])").count() == 0) continue;
            month(calendar).selectOption(monthValue);
            Locator chosen = null;
            LocalDate chosenDate = null;
            for (Locator day : calendar.locator("button[data-day], td[data-day] button, button[aria-label]").all()) {
                if (!day.isVisible() || !day.isEnabled()) continue;
                Locator cell = day.locator("xpath=ancestor::td[@data-disabled][1]");
                String disabled = day.getAttribute("data-disabled");
                if (disabled == null && cell.count() > 0) disabled = cell.getAttribute("data-disabled");
                if (disabled != null && !disabled.equals("false")) continue;
                LocalDate value = dayDate(calendar, day);
                if (value == null || (earliest != null && value.isBefore(earliest)) || (latest != null && value.isAfter(latest))) continue;
                if (chosenDate == null || Math.abs(ChronoUnit.DAYS.between(desired, value)) < Math.abs(ChronoUnit.DAYS.between(desired, chosenDate))) {
                    chosen = day;
                    chosenDate = value;
                }
            }
            if (chosen != null) {
                assertThat(chosen).isEnabled();
                chosen.click();
                return chosenDate;
            }
        }
        throw unavailable();
    }

    public LocalDate set(Locator button, LocalDate preferred, LocalDate earliest, LocalDate latest) {
        String current = button.innerText().strip();
        if (current.equals(preferred.format(DISPLAY)) && (earliest == null || !preferred.isBefore(earliest))
                && (latest == null || !preferred.isAfter(latest))) return preferred;
        button.click();
        String elementId = button.getAttribute("id");
        String id = button.getAttribute("aria-controls");
        // The trigger's visible name changes from "Select date" to the selected date.
        // Resolve the same field by its stable attributes for the post-selection check.
        Locator trigger = elementId != null && !elementId.isBlank()
                ? page.locator("[id='" + elementId.replace("\\", "\\\\").replace("'", "\\'") + "']")
                : id != null ? page.locator("[aria-controls='" + id.replace("\\", "\\\\").replace("'", "\\'") + "']") : button;
        Locator calendar = id == null ? page.locator("[role=dialog][data-state=open]:visible").last()
                : page.locator("[id='" + id.replace("\\", "\\\\").replace("'", "\\'") + "'][role=dialog]");
        assertThat(calendar).isVisible();
        LocalDate selected = select(calendar, preferred, earliest, latest);
        assertThat(calendar).isHidden();
        assertThat(trigger).hasText(selected.format(DISPLAY));
        return selected;
    }

    private IllegalStateException unavailable() { return new IllegalStateException("QA_DATE_UNAVAILABLE"); }
}
