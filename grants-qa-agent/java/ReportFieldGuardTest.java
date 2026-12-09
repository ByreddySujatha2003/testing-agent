package tests;

import base.ReportFieldGuard;
import com.microsoft.playwright.*;
import java.util.*;
import org.testng.Assert;
import org.testng.annotations.*;
import pages.ManageReportsPage;

public class ReportFieldGuardTest {
    private Playwright playwright;
    private Browser browser;
    private Page page;
    private String saved = "{}";
    private boolean reject;
    private boolean discard;
    private boolean hideSave;
    private static final String HTML = """
        <button onclick="load()">Milestones</button>
        <button id="save">Save</button><div id="fields"></div>
        <script>
        const state=SAVED;
        function load(){
          document.querySelector('#fields').innerHTML='<p id=loading>Loading controls...</p>';
          setTimeout(()=>{
            document.querySelector('#fields').innerHTML=`<p id=loading>Loading controls...</p>
              <input id="technical-milestone-0-percentage" inputmode="decimal" required>
              <input placeholder="Optional"><input placeholder="Optional">
              <input type="number" min="1" max="5" step="2">
              <select onchange="setTimeout(()=>document.querySelector('#fields').insertAdjacentHTML('beforeend','<textarea id=conditional-narrative required></textarea>'),100)"><option value="">Select type</option><option value="yes">Yes</option></select>
              <input type="radio" name="answer" value="yes"><input type="radio" name="answer" value="no">
              <input type="checkbox" required><input type="checkbox" aria-label="Not applicable">
              <input type="date"><input id="budget-12-funds-expended" type="number"><input readonly value="calculated"><input disabled><input hidden>
              <button aria-haspopup="dialog" aria-label="Saved date">12/08/2026</button>`;
            setTimeout(()=>{document.querySelector('#fields').insertAdjacentHTML('beforeend',
              '<textarea id="technical-milestone-0-narrative" required></textarea>');
              if(state.conditional)document.querySelector('#fields').insertAdjacentHTML('beforeend','<textarea id=conditional-narrative required></textarea>');
              document.querySelector('#loading').remove();restore();},250);
          },250);
        }
        function controls(){return [...document.querySelectorAll('#fields input:not([readonly]):not([disabled]):not([hidden]),#fields textarea,#fields select')];}
        function restore(){controls().forEach((e,i)=>{const v=state[i];if(v!==undefined){if(e.type==='checkbox'||e.type==='radio')e.checked=v;else e.value=v;}});}
        document.querySelector('#save').onclick=async()=>{
          const button=document.querySelector('#save');button.disabled=true;
          const data={conditional:!!document.querySelector('#conditional-narrative')};controls().forEach((e,i)=>data[i]=e.type==='radio'||e.type==='checkbox'?e.checked:e.value);
          await fetch('/api/report',{method:'POST',body:JSON.stringify(data)});button.disabled=false;if(HIDESAVE)button.remove();
        };
        </script>
        """;
    @BeforeMethod public void start() {
        playwright=Playwright.create();browser=playwright.chromium().launch(new BrowserType.LaunchOptions().setHeadless(true));
        page=browser.newPage();saved="{}";reject=false;discard=false;hideSave=false;
        page.route("http://127.0.0.1/api/report",route->{
            if(!reject && !discard)saved=route.request().postData();
            route.fulfill(new Route.FulfillOptions().setStatus(reject?422:200).setBody("{}"));
        });
        page.route("http://127.0.0.1/report",route->route.fulfill(new Route.FulfillOptions()
                .setContentType("text/html").setBody(HTML.replace("SAVED",saved).replace("HIDESAVE",Boolean.toString(hideSave)))));
        page.navigate("http://127.0.0.1/report");
    }
    @Test public void lazyNarrativesAndEveryControlAreFilledSavedAndReloaded() {
        ManageReportsPage reports=new ManageReportsPage(page);
        reports.SAmilestone();reports.saveButton();
        reports.verifySavedReport(()->{page.reload();page.evaluate("load()");});
        Assert.assertFalse(page.locator("#technical-milestone-0-narrative").inputValue().isBlank());
        Assert.assertFalse(page.locator("#conditional-narrative").inputValue().isBlank());
        Assert.assertEquals(page.locator("input[type=number]").first().inputValue(),"5");
        Assert.assertEquals(page.locator("select").inputValue(),"yes");
        Assert.assertEquals(page.locator("input[type=radio]:checked").count(),1);
        Assert.assertTrue(page.locator("input[type=checkbox]").first().isChecked());
        Assert.assertFalse(page.locator("input[type=checkbox]").last().isChecked());
        Assert.assertEquals(page.locator("input[readonly]").inputValue(),"calculated");
        Assert.assertEquals(page.locator("#budget-12-funds-expended").inputValue(),"0");
    }
    @Test public void saveButtonMayDisappearAfterSuccessfulSave() {
        hideSave=true;page.reload();
        ManageReportsPage reports=new ManageReportsPage(page);
        reports.SAmilestone();reports.saveButton();
        reports.verifySavedReport(()->{page.reload();page.evaluate("load()");});
    }
    @Test public void baselineRowsAreDiscoveredFromTheFormInsteadOfFixedRowCounts() {
        StringBuilder html=new StringBuilder();
        for(int row=0;row<16;row++)html.append("<input type=number id=baseline-milestone-"+row+"-period-0>");
        for(int row=0;row<5;row++)html.append("<input type=number id=baseline-workforce-"+row+"-period-0>");
        page.setContent(html.toString());
        ReportFieldGuard guard=new ReportFieldGuard(page);guard.fill("Milestones",false);
        for(Locator input:page.locator("input").all())Assert.assertEquals(input.inputValue(),"100");
    }
    @Test public void networkTextCellsRejectWordsButNumericValuesSaveAndReload() {
        String html="""
          <button>Network</button><button id="save">Save</button><div id="fields"></div>
          <script>
          const state=SAVED;
          for(let row=0;row<11;row++){
            fields.insertAdjacentHTML('beforeend',`<select id="baseline-network-${row}-mile-type">
              <option value="">Select</option><option value="Route Miles">Route Miles</option></select>`);
            for(let period=0;period<3;period++)fields.insertAdjacentHTML('beforeend',
              `<input type="text" id="baseline-network-${row}-period-${period}">`);
          }
          const controls=()=>[...fields.querySelectorAll('input,select')];
          controls().forEach(e=>{
            e.value=state[e.id]??'';e.dataset.accepted=e.value;
            if(e.tagName==='INPUT')e.oninput=()=>{
              if(/^\\d*$/.test(e.value)||e.value==='N/A')e.dataset.accepted=e.value;
              else e.value=e.dataset.accepted;
            };
          });
          document.querySelector('#save').onclick=async()=>{
            const button=document.querySelector('#save');button.disabled=true;
            await fetch('/api/report',{method:'POST',body:JSON.stringify(Object.fromEntries(controls().map(e=>[e.id,e.value])))});
            button.disabled=false;
          };
          </script>
          """;
        page.route("http://127.0.0.1/network",route->route.fulfill(new Route.FulfillOptions()
                .setContentType("text/html").setBody(html.replace("SAVED",saved))));
        page.navigate("http://127.0.0.1/network");
        page.locator("input").first().fill("Sample report value");
        Assert.assertEquals(page.locator("input").first().inputValue(),"");
        ManageReportsPage reports=new ManageReportsPage(page);
        reports.BRnetwork();reports.saveButton();
        reports.verifySavedReport(page::reload);
        Assert.assertEquals(page.locator("input").count(),33);
        for(int row=0;row<11;row++) {
            Assert.assertEquals(page.locator("#baseline-network-"+row+"-period-0").inputValue(),"10");
            Assert.assertEquals(page.locator("#baseline-network-"+row+"-period-1").inputValue(),"20");
            Assert.assertEquals(page.locator("#baseline-network-"+row+"-period-2").inputValue(),"100");
        }
        for(Locator select:page.locator("select").all())Assert.assertEquals(select.inputValue(),"Route Miles");
    }
    @Test public void allBaselineTabsRepairRepeatedValuesAndEndAtOneHundred() {
        StringBuilder html=new StringBuilder();
        for(String prefix:List.of("milestone-0-period-", "network-2-period-", "workforce-3-period-", "indicator-10-25-")) {
            // Reversed DOM order and sparse period IDs must still use chronological column order.
            for(int period:List.of(9,7))html.append("<input id='baseline-"+prefix+period+"' value='100'>");
        }
        html.append("<input id=baseline-milestone-8-period-0 readonly value=75>");
        html.append("<input id=baseline-milestone-9-period-0 disabled value=80>");
        page.setContent(html.toString());
        ReportFieldGuard guard=new ReportFieldGuard(page);guard.fill("Milestones",false);
        for(String prefix:List.of("milestone-0-period-", "network-2-period-", "workforce-3-period-", "indicator-10-25-")) {
            Assert.assertEquals(page.locator("#baseline-"+prefix+"7").inputValue(),"10");
            Assert.assertEquals(page.locator("#baseline-"+prefix+"9").inputValue(),"100");
        }
        Assert.assertEquals(page.locator("input[readonly]").inputValue(),"75");
        Assert.assertEquals(page.locator("input[disabled]").inputValue(),"80");
        // A valid partial draft keeps its ascending saved values when retried.
        page.locator("#baseline-network-2-period-7").fill("35");
        guard.fill("Network",false);
        Assert.assertEquals(page.locator("#baseline-network-2-period-7").inputValue(),"35");
    }
    @Test public void longBaselineRowsDoNotExhaustTheOriginalSampleArray() {
        StringBuilder html=new StringBuilder();
        for(int period=0;period<16;period++)html.append("<input id=baseline-milestone-0-period-"+period+" value=0>");
        page.setContent(html.toString());
        new ReportFieldGuard(page).fill("Milestones",false);
        int previous=-1;
        for(int period=0;period<16;period++) {
            int value=Integer.parseInt(page.locator("#baseline-milestone-0-period-"+period).inputValue());
            Assert.assertTrue(value>previous);previous=value;
        }
        Assert.assertEquals(previous,100);
    }

    private void projectReportingFixture(boolean futureYear) {
        page.setContent("""
          <form><input id="projectName"><div><label>Period of Performance Start Date</label>
            <button type="button" id="start" aria-haspopup="dialog" aria-controls="calendar" onclick="openCalendar(this)">Select date</button></div>
            <div><label>Period of Performance End Date</label>
            <button type="button" id="end" aria-haspopup="dialog" aria-controls="calendar" onclick="openCalendar(this)">Select date</button></div>
            <div><label>Award Received Date</label>
            <button type="button" id="award" aria-haspopup="dialog" aria-controls="calendar" onclick="openCalendar(this)">Select date</button></div></form>
          <div role="dialog" id="calendar" hidden>
            <select aria-label="Choose the Year" id="year" onchange="renderDays()"><option>2027</option>FUTURE</select>
            <select aria-label="Choose the Month" id="month" onchange="renderDays()"></select><div id="days"></div></div>
          <script>
          let trigger;
          for(let m=0;m<12;m++)month.add(new Option(String(m+1),String(m)));
          function openCalendar(button){trigger=button;calendar.hidden=false;renderDays();}
          function renderDays(){days.innerHTML='';
            for(const iso of ['2027-04-10','2027-10-01','2028-04-01','2029-04-01']) {
              const [y,m,d]=iso.split('-').map(Number);
              if(y!==Number(year.value)||m!==Number(month.value)+1)continue;
              const button=document.createElement('button');button.dataset.day=iso;button.textContent=String(d);
              button.onclick=()=>{trigger.textContent=`${String(m).padStart(2,'0')}/${String(d).padStart(2,'0')}/${y}`;calendar.hidden=true;};
              days.append(button);
            }
          }
          </script>
          """.replace("FUTURE",futureYear?"<option>2028</option>":""));
    }
    private void selectReportingDates() throws Exception {
        selectReportingDates(java.time.LocalDate.of(2027,10,1));
    }
    private void selectReportingDates(java.time.LocalDate desiredEnd) throws Exception {
        ProjectTest project=new ProjectTest();
        var field=base.BaseTest.class.getDeclaredField("page");field.setAccessible(true);field.set(project,page);
        var method=ProjectTest.class.getDeclaredMethod("selectGeneratedProjectDates",
                java.time.LocalDate.class,java.time.LocalDate.class,java.time.LocalDate.class);
        method.setAccessible(true);
        method.invoke(project,java.time.LocalDate.of(2027,3,30),desiredEnd,java.time.LocalDate.of(2027,3,30));
    }
    @Test public void generatedDatesKeepTwoReportPeriodsAfterTheStartMovesToAnEnabledDay() throws Exception {
        projectReportingFixture(true);selectReportingDates();
        Assert.assertEquals(page.locator("#start").innerText(),"04/10/2027");
        Assert.assertEquals(page.locator("#end").innerText(),"04/01/2028");
        Assert.assertEquals(page.locator("#award").innerText(),"04/10/2027");
    }
    @Test public void generatedDatesCannotExpandToAFourthReportingPeriod() throws Exception {
        projectReportingFixture(true);
        page.locator("#year").evaluate("e=>e.add(new Option('2029','2029'))");
        selectReportingDates(java.time.LocalDate.of(2029,4,1));
        Assert.assertEquals(page.locator("#start").innerText(),"04/10/2027");
        Assert.assertEquals(page.locator("#end").innerText(),"04/01/2028");
    }
    @Test public void generatedDatesStopWhenTwoReportingPeriodsCannotFitInTheCalendar() {
        projectReportingFixture(false);
        var error=Assert.expectThrows(java.lang.reflect.InvocationTargetException.class,this::selectReportingDates);
        Assert.assertEquals(error.getCause().getMessage(),"QA_PROJECT_REPORT_RANGE_UNAVAILABLE");
        Assert.assertEquals(page.locator("#end").innerText(),"Select date");
    }
    @Test public void dateSelectionUsesTheCalendarOwnedByItsField() {
        page.setContent("""
          <div role="dialog" id="old"><select aria-label="Choose the Year"><option>2025</option><option>2026</option></select></div>
          <button id="target" aria-haspopup="dialog" aria-controls="current" onclick="document.querySelector('#current').hidden=false">Select date</button>
          <div role="dialog" id="current" hidden>
            <select aria-label="Choose the Year"><option>2025</option><option>2026</option></select>
            <select aria-label="Choose the Month"><option value="11">December</option></select>
            <button aria-label="Tuesday, December 8th, 2026" onclick="document.querySelector('#target').innerText='12/08/2026';document.querySelector('#current').hidden=true">8</button>
          </div>
          """);
        new ReportFieldGuard(page).setDate(page.locator("#target"),java.time.LocalDate.of(2026,12,8));
        Assert.assertEquals(page.locator("#old select").inputValue(),"2025");
        Assert.assertEquals(page.locator("#current select").first().inputValue(),"2026");
        page.evaluate("""
          () => {
            document.querySelector('#target').innerText='Select date';
            const old=document.querySelector('#current button');old.disabled=true;old.dataset.day='12/8/2026';
            const alternative=document.createElement('button');alternative.dataset.day='9/12/2026';
            alternative.textContent='9';alternative.onclick=()=>{
              document.querySelector('#target').innerText='12/09/2026';document.querySelector('#current').hidden=true;};
            document.querySelector('#current').append(alternative);
          }
          """);
        new ReportFieldGuard(page).setDate(page.locator("#target"),java.time.LocalDate.of(2026,12,8));
        Assert.assertEquals(page.locator("#target").innerText(),"12/09/2026");
    }
    @Test public void existingCollaboratorsInPlainTableCellsAreReused() {
        page.setContent("""
          <button>Collaborators</button><button>+ Load from Baseline</button>
          <table><thead><tr><td>Organization Name</td></tr></thead><tbody><tr>
            <td>Subrecipient</td><td>Sample Organization</td><td>Contact</td><td>report@example.com</td>
          </tr></tbody></table>
          """);
        new ManageReportsPage(page).SAcollaborators();
        Assert.assertEquals(page.locator("tbody tr").count(),1);
    }
    @Test public void retryingBaselineReusesItsExistingCollaborator() {
        page.setContent("""
          <button>Collaborators</button>
          <table><thead><tr><td>Organization Name</td></tr></thead><tbody><tr>
            <td>Subrecipient</td><td>Sample Organization</td><td>Report Contact</td><td>report@example.com</td><td>Funded Collaboration</td>
          </tr></tbody></table>
          """);
        new ManageReportsPage(page).BRcollaborators("Sample Organization", "Report Contact", "report@example.com", "Funded Collaboration");
        Assert.assertEquals(page.locator("tbody tr").count(),1);
    }

    private void openClearanceFixture() {
        String html="""
          <form id="editor" onsubmit="event.preventDefault()"><input id="projectName" value="Project">
            <div><label>Period of Performance Start Date</label><button type="button" id="project-start">12/01/2026</button></div>
            <div><label>Period of Performance End Date</label><button type="button" id="project-end">12/20/2026</button></div>
            <div><label>Environmental Clearance Date</label>
              <button type="button" aria-haspopup="dialog" aria-controls="clearance-calendar" onclick="document.querySelector('#clearance-calendar').hidden=false">Select date</button>
            </div><button type="button" id="update">Update</button>
          </form>
          <div role="dialog" id="clearance-calendar" hidden>
            <select aria-label="Choose the Year"><option>2026</option></select>
            <select aria-label="Choose the Month"><option value="11">December</option></select>
            <button data-day="2026-12-08" disabled>8</button>
            <button data-day="9/12/2026" aria-label="Wednesday, December 9th, 2026" onclick="document.querySelector('[aria-controls]').innerText='12/09/2026';document.querySelector('#clearance-calendar').hidden=true">9</button>
          </div>
          <h3>Environmental Clearance Date (MM/DD/YYYY)</h3><p id="saved-date"></p>
          <script>
          const state=SAVED;
          document.querySelector('#saved-date').innerText=state.date||'Not provided';
          document.querySelector('#editor').hidden=!!state.date;
          document.querySelector('#update').onclick=async()=>{
            const response=await fetch('/api/report',{method:'POST',body:JSON.stringify({date:document.querySelector('[aria-controls]').innerText})});
            if(response.ok)document.querySelector('#editor').hidden=true;
          };
          </script>
          """;
        page.route("http://127.0.0.1/clearance",route->route.fulfill(new Route.FulfillOptions()
                .setContentType("text/html").setBody(html.replace("SAVED",saved))));
        page.navigate("http://127.0.0.1/clearance");
    }
    @Test public void dateTriggerCanBeLocatedByItsOldSelectDateLabel() {
        openClearanceFixture();
        var selected=new base.DatePicker(page).set(page.getByRole(com.microsoft.playwright.options.AriaRole.BUTTON,
                new Page.GetByRoleOptions().setName("Select date").setExact(true)),java.time.LocalDate.of(2026,12,8),null,null);
        Assert.assertEquals(selected,java.time.LocalDate.of(2026,12,9));
        Assert.assertEquals(page.locator("[aria-controls='clearance-calendar']").innerText(),"12/09/2026");
    }
    @Test public void clearanceSelectionClicksUpdateAndPersistsAfterReload() {
        openClearanceFixture();
        var selected=new pages.ProjectPage(page).updateEnvironmentalClearanceDate();
        Assert.assertEquals(new com.google.gson.Gson().fromJson(saved,com.google.gson.JsonObject.class).get("date").getAsString(),"12/09/2026");
        page.reload();
        new ManageReportsPage(page).assertEnvironmentalClearanceDate(selected);
        Assert.assertFalse(page.locator("#projectName").isVisible());
    }
    @Test public void clearanceCannotUseProjectBoundaryDatesOrSaveWithoutAnInteriorDay() {
        openClearanceFixture();
        page.locator("#project-start").evaluate("e=>e.textContent='12/09/2026'");
        page.locator("#project-end").evaluate("e=>e.textContent='12/10/2026'");
        var error=Assert.expectThrows(IllegalStateException.class,()->new pages.ProjectPage(page).updateEnvironmentalClearanceDate());
        Assert.assertEquals(error.getMessage(),"QA_DATE_UNAVAILABLE");
        Assert.assertEquals(saved,"{}");
        Assert.assertTrue(page.locator("#projectName").isVisible());
    }
    @Test public void rejectedClearanceUpdateCannotContinueToBaselineSubmission() {
        reject=true;openClearanceFixture();
        var error=Assert.expectThrows(IllegalStateException.class,()->new pages.ProjectPage(page)
                .updateEnvironmentalClearanceDate(java.time.LocalDate.of(2026,12,8)));
        Assert.assertEquals(error.getMessage(),"QA_PROJECT_CLEARANCE_UPDATE_FAILED");
        Assert.assertTrue(page.locator("#projectName").isVisible());
        Assert.assertEquals(saved,"{}");
    }
    @Test public void awardDateUsesOnlyEnabledDaysWithinProjectDates() {
        page.setContent("""
          <form><input id="projectName">
            <div><label>Period of Performance Start Date *</label><button type="button" aria-haspopup="dialog" aria-controls="start" onclick="document.querySelector('#start').hidden=false">Select date</button></div>
            <div><label>Period of Performance End Date *</label><button type="button" aria-haspopup="dialog" aria-controls="end" onclick="document.querySelector('#end').hidden=false">Select date</button></div>
            <div><label>Award Received Date *</label><button type="button" aria-haspopup="dialog" aria-controls="award" onclick="document.querySelector('#award').hidden=false">Select date</button></div>
          </form><script>
          for(const id of ['start','end','award']){
            const dialog=document.createElement('div');dialog.id=id;dialog.setAttribute('role','dialog');dialog.hidden=true;
            dialog.innerHTML=`<select aria-label="Choose the Year"><option value="2027">2027</option></select><select aria-label="Choose the Month"><option value="11">December</option></select>`;
            for(const day of [5,8,9,10,11,12,15]){
              const button=document.createElement('button');button.textContent=day;button.dataset.day=`2027-12-${String(day).padStart(2,'0')}`;
              if((id==='start'&&day!==9)||(id==='end'&&day!==12)||(id==='award'&&day===10))button.disabled=true;
              button.onclick=()=>{document.querySelector(`[aria-controls=${id}]`).innerText=`12/${String(day).padStart(2,'0')}/2027`;dialog.hidden=true;};
              dialog.append(button);
            }
            document.body.append(dialog);
          }
          </script>
          """);
        var selected=new pages.ProjectPage(page).selectProjectDates(java.time.LocalDate.of(2027,12,8),
                java.time.LocalDate.of(2027,12,12),java.time.LocalDate.of(2027,12,5));
        Assert.assertEquals(selected.get(0),java.time.LocalDate.of(2027,12,9));
        Assert.assertEquals(selected.get(1),java.time.LocalDate.of(2027,12,12));
        Assert.assertFalse(selected.get(2).isBefore(selected.get(0)));
        Assert.assertFalse(selected.get(2).isAfter(selected.get(1)));
        Assert.assertNotEquals(selected.get(2),java.time.LocalDate.of(2027,12,10));
    }
    @Test public void noEnabledDateInsideBoundsStopsWithoutClickingOtherDates() {
        page.setContent("""
          <div role="dialog"><select aria-label="Choose the Year"><option>2027</option></select>
            <select aria-label="Choose the Month"><option value="11">December</option></select>
            <button data-day="2027-12-09" onclick="window.clicked=true">9</button>
            <button data-day="2027-12-10" disabled>10</button>
          </div>
          """);
        var date=java.time.LocalDate.of(2027,12,10);
        var failure=Assert.expectThrows(IllegalStateException.class,()->new base.DatePicker(page)
                .select(page.locator("[role=dialog]"),date,date,date));
        Assert.assertEquals(failure.getMessage(),"QA_DATE_UNAVAILABLE");
        Assert.assertNotEquals(page.evaluate("window.clicked"),Boolean.TRUE);
    }
    @Test public void indirectExpenseBothRowsKeepTheirOwnFromAndToDatesAfterReload() {
        String html="""
          <meta charset="UTF-8"><button onclick="fields.hidden=false;other.hidden=true">Indirect Expense</button><button id="save">Save</button>
          <div id="other"><input placeholder="12-3456789" value="12-3456789"></div><div id="fields" hidden></div>
          <script>
          const state=SAVED;
          for(let row=0;row<2;row++){
            const item=document.createElement('div');
            item.innerHTML=`<input placeholder="0–100" id="rate-${row}">`;
            for(const kind of ['from','to']){
              const key=`${kind}-${row}`,id=`calendar-${key}`;
              item.insertAdjacentHTML('beforeend',`<button type="button" id="${key}" aria-haspopup="dialog" aria-controls="${id}">${state[key]||'Select date'}</button>
                <div role="dialog" id="${id}" hidden>
                  <select aria-label="Choose the Year"><option value="2027">2027</option></select>
                  <select aria-label="Choose the Month"><option value="11">December</option></select>
                  <button disabled aria-label="Wednesday, December 8th, 2027">8</button>
                  <button data-day="9/12/2027" aria-label="Thursday, 9th December 2027">9</button>
                </div>`);
            }
            fields.append(item);
          }
          document.querySelectorAll('#fields input').forEach(e=>e.value=state[e.id]||'');
          document.querySelectorAll('button[aria-controls]').forEach(button=>{
            const calendar=document.getElementById(button.getAttribute('aria-controls'));
            button.onclick=()=>calendar.hidden=false;
            calendar.querySelector('[data-day]').onclick=()=>{button.innerText='12/09/2027';calendar.hidden=true;};
          });
          document.querySelector('#save').onclick=async()=>{
            const button=document.querySelector('#save');button.disabled=true;
            const data={};document.querySelectorAll('#fields input,button[aria-controls]').forEach(e=>data[e.id]=e.tagName==='INPUT'?e.value:e.innerText);
            await fetch('/api/report',{method:'POST',body:JSON.stringify(data)});button.disabled=false;
          };
          </script>
          """;
        page.route("http://127.0.0.1/indirect",route->route.fulfill(new Route.FulfillOptions()
                .setContentType("text/html").setBody(html.replace("SAVED",saved))));
        page.navigate("http://127.0.0.1/indirect");
        page.getByRole(com.microsoft.playwright.options.AriaRole.BUTTON,
                new Page.GetByRoleOptions().setName("Indirect Expense")).click();
        ReportFieldGuard guard=new ReportFieldGuard(page);
        for(Locator button:page.locator("button[aria-controls]").all())
            guard.setDate(button,java.time.LocalDate.of(2027,12,8));
        {
            ManageReportsPage reports=new ManageReportsPage(page);
            reports.SAIndirectExpense();reports.saveButton();reports.verifySavedReport(page::reload);
            for(Locator button:page.locator("button[aria-controls]").all())Assert.assertEquals(button.innerText(),"12/09/2027");
            Assert.assertEquals(page.locator("button[aria-controls]").count(),4);
            Assert.assertEquals(page.locator("[role=dialog]:visible").count(),0);
        }
    }
    @Test public void persistedNumericFormattingPreservesValueButChangedAmountsFail() {
        page.setContent("<input id=amount inputmode=decimal value=12>");
        ReportFieldGuard guard=new ReportFieldGuard(page);var expected=guard.snapshot();
        page.locator("#amount").fill("12.00");guard.verify(expected);
        page.locator("#amount").fill("13.00");Assert.expectThrows(AssertionError.class,()->guard.verify(expected));
        page.locator("#amount").fill("");Assert.expectThrows(AssertionError.class,()->guard.verify(expected));
    }
    @Test public void valuesLostOnReloadNeverCountAsSaved() {
        discard=true;
        ManageReportsPage reports=new ManageReportsPage(page);
        reports.SAmilestone();reports.saveButton();
        Assert.expectThrows(AssertionError.class,()->reports.verifySavedReport(()->{page.reload();page.evaluate("load()");}));
    }
    @Test public void newlyRenderedEmptyFieldsCannotPassSavedVerification() {
        page.setContent("<input id=baseline-network-0-period-0 value=10>");
        ReportFieldGuard guard=new ReportFieldGuard(page);var expected=guard.snapshot();
        page.evaluate("document.body.insertAdjacentHTML('beforeend','<textarea placeholder=Optional></textarea>')");
        Assert.expectThrows(AssertionError.class,()->guard.verify(expected));
    }
    @Test public void applicationSaveRejectionStopsTheReport() {
        reject=true;
        ManageReportsPage reports=new ManageReportsPage(page);reports.SAmilestone();
        IllegalStateException error=Assert.expectThrows(IllegalStateException.class,reports::saveButton);
        Assert.assertEquals(error.getMessage(),"QA_REPORT_SAVE_REJECTED");
    }
    @Test public void fieldsWithoutIdsSelectsAndCalendarValuesAreVerified() {
        ManageReportsPage reports=new ManageReportsPage(page);reports.SAmilestone();
        var guard=new ReportFieldGuard(page);var expected=guard.snapshot();
        page.locator("input[placeholder=Optional]").last().fill("changed");
        Assert.expectThrows(AssertionError.class,()->guard.verify(expected));
    }
    @Test public void individualAnnualFillsSubmitsAndDownloadsThenRetriesOnlyDownload() throws Exception {
        String html="""
          <h1>Baseline Report</h1><button>View Baseline Report</button>
          <div class="rounded-2xl"><span>Annual Report</span><button>2027</button>
            <table><tbody><tr><td>Final Annual Report</td><td id="status">Draft</td><td>
            <button onclick="editor.hidden=false;show('Annual Report')">Create</button>
            <button onclick="confirmation.hidden=false">Complete</button>
            <button onclick="location.href='/annual-download'">Download</button></td></tr></tbody></table></div>
          <button id="confirmation" hidden onclick="submitReport()">Complete Report</button>
          <div id="editor" hidden><div id="tabs"></div><div id="fields"></div>
            <button id="save" onclick="saveSection()">Save</button>
            <button aria-label="Close report" onclick="editor.hidden=true">Close report</button></div>
          <script>
          const state=STATE;state.fields??={};state.submissions??=0;
          // window.status is a browser property, so use an explicit element reference.
          document.getElementById('status').textContent=state.submitted?'Submitted':'Draft';
          for(const section of ['Addendum A','Addendum B','Addendum C','Certification','Annual Report']){
            const button=document.createElement('button');button.textContent=section;
            button.innerHTML+='<svg><title>Section complete</title></svg>';
            button.onclick=()=>show(section);tabs.append(button);
          }
          function show(section){
            if(section.startsWith('Addendum'))fields.innerHTML=`<input id="${section.replace(' ','-')}" aria-label="Location ID, row 1">`;
            else if(section==='Certification')fields.innerHTML=`<input id="certification-name-title"><input id="certification-telephone">
              <input id="certification-email" type="email"><input id="certification-signature">
              <button aria-haspopup="dialog" id="cert-date">TODAY</button>`;
            else fields.innerHTML='<div class="rounded-lg"><textarea id="annual-answer" placeholder="Enter your answer here (600 words or less)..."></textarea></div>';
            fields.querySelectorAll('input,textarea').forEach(e=>e.value=state.fields[e.id]??'');
          }
          async function saveSection(){
            fields.querySelectorAll('input,textarea').forEach(e=>state.fields[e.id]=e.value);
            await fetch('/api/report',{method:'POST',body:JSON.stringify(state)});
          }
          async function submitReport(){state.submitted=true;state.submissions++;
            await fetch('/api/report',{method:'POST',body:JSON.stringify(state)});
            document.getElementById('status').textContent='Submitted';confirmation.hidden=true;}
          </script>
          """;
        saved="{}";
        page.route("http://127.0.0.1/annual",route->route.fulfill(new Route.FulfillOptions().setContentType("text/html")
                .setBody(html.replace("STATE",saved).replace("TODAY",java.time.LocalDate.now().format(java.time.format.DateTimeFormatter.ofPattern("MM/dd/uuuu"))))));
        int[] downloads={0};
        page.route("http://127.0.0.1/annual-download",route->{downloads[0]++;
            route.fulfill(new Route.FulfillOptions().setHeaders(Map.of("Content-Disposition","attachment; filename=annual.pdf"))
                .setContentType("application/pdf").setBody("%PDF-1.4 synthetic annual report"));});
        var directory=java.nio.file.Files.createTempDirectory("annual-completion-");
        Map<String,String> properties=Map.of("qa.report.session","true","qa.report.CLIENT","Fixture client",
                "qa.report.PROJECT","Fixture project","qa.report.PERIOD","Final Annual Report","qa.report.YEAR","2027",
                "qa.report.ALLOW_SUBMITTED","false","qa.download.dir",directory.toString(),"qa.proof.dir",directory.toString());
        Map<String,String> previous=new HashMap<>();
        try {
            properties.forEach((key,value)->{previous.put(key,System.getProperty(key));System.setProperty(key,value);});
            ReportActionsTest action=new ReportActionsTest();
            var target=base.BaseTest.class.getDeclaredField("page");target.setAccessible(true);target.set(action,page);
            for(var entry:Map.of("reportScope","Fixture client\nFixture project","reportUrl","http://127.0.0.1/annual").entrySet()) {
                var field=ReportActionsTest.class.getDeclaredField(entry.getKey());field.setAccessible(true);field.set(action,entry.getValue());
            }
            action.completeAnnual();
            var result=new com.google.gson.Gson().fromJson(saved,com.google.gson.JsonObject.class);
            Assert.assertTrue(result.get("submitted").getAsBoolean());
            Assert.assertEquals(result.get("submissions").getAsInt(),1);
            Assert.assertEquals(result.getAsJsonObject("fields").size(),8);
            Assert.assertEquals(downloads[0],1);
            Assert.assertTrue(java.nio.file.Files.size(directory.resolve("annual-report-for-final-annual-report.pdf"))>0);
            var duplicate=Assert.expectThrows(IllegalStateException.class,action::completeAnnual);
            Assert.assertEquals(duplicate.getMessage(),"QA_REPORT_ALREADY_SUBMITTED");
            System.setProperty("qa.report.ALLOW_SUBMITTED","true");
            action.completeAnnual();
            result=new com.google.gson.Gson().fromJson(saved,com.google.gson.JsonObject.class);
            Assert.assertEquals(result.get("submissions").getAsInt(),1);
            Assert.assertEquals(downloads[0],2);
        } finally {
            previous.forEach((key,value)->{if(value==null)System.clearProperty(key);else System.setProperty(key,value);});
            try(var paths=java.nio.file.Files.walk(directory)){for(var path:paths.sorted(Comparator.reverseOrder()).toList())java.nio.file.Files.deleteIfExists(path);}
        }
    }
    @AfterMethod(alwaysRun=true) public void stop(){if(browser!=null)browser.close();if(playwright!=null)playwright.close();}
}
