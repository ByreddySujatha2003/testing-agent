package tests;

import com.microsoft.playwright.*;
import java.nio.file.*;
import java.util.*;
import org.testng.Assert;
import org.testng.annotations.Test;

public class CancelDraftTest {
    private String shell() {
        return "<button onclick=\"location.href='/clients'\">Clients</button>";
    }
    private String clientPage(boolean brokenCancel) {
        String form="""
            <h1>Manage Clients</h1>
            <div class="group relative"><h3 onclick="location.href='/projects'">Fixture Client</h3></div>
            <button id="open-client" onclick="editor.hidden=false;this.hidden=true">Create Client</button>
            <form id="editor" hidden onsubmit="event.preventDefault()">
            FIELDS<button type="button" onclick="cancelDraft()">Cancel</button>
            <button type="button" onclick="sessionStorage.saveClicks=1">Create Client</button></form>
            <script>
            function cancelDraft(){
              const data=Object.fromEntries([...editor.querySelectorAll('input')].map(e=>[e.name,e.value]));
              const cancelled=JSON.parse(sessionStorage.cancelledClients??'[]');cancelled.push(data);
              sessionStorage.cancelledClients=JSON.stringify(cancelled);
              if(BROKEN)sessionStorage.createdClient=data.name;
              editor.reset();editor.hidden=true;document.getElementById('open-client').hidden=false;
            }
            if(sessionStorage.createdClient){const card=document.createElement('div');card.className='group relative';
              const heading=document.createElement('h3');heading.textContent=sessionStorage.createdClient;card.append(heading);document.body.append(card);}
            </script>
            """;
        StringBuilder fields=new StringBuilder();
        String[][] names={{"name","Client Name *"},{"organization","Recipient Organization *"},
                {"address","Recipient Address *"},{"city","City *"},{"state","State *"},
                {"zip","Zipcode *"},{"description","Client Description"}};
        for(String[] field:names)fields.append("<input name='"+field[0]+"' aria-label='"+field[1]+"'>");
        return form.replace("FIELDS",fields).replace("BROKEN",Boolean.toString(brokenCancel));
    }
    private String projectPage(boolean brokenCancel) {
        return """
            <table><tbody id="projects"><tr><td><span title="Existing Project">Existing Project</span></td></tr></tbody></table>
            <button onclick="editor.hidden=false">Create Project</button>
            <form id="editor" hidden onsubmit="event.preventDefault()">
              <input id="projectName"><input id="description"><input id="awardIdentificationNumber"><input id="ueiNumber">
              <select id="awardStatus"><option value="">Select</option><option value="41">Applied</option></select>
              DATES<button type="button" onclick="cancelDraft()">Cancel</button>
              <button type="button" onclick="sessionStorage.saveClicks=1">Save</button></form>
            <script>
            function cancelDraft(){
              const data=Object.fromEntries([...editor.querySelectorAll('input,select')].map(e=>[e.id,e.value]));
              const cancelled=JSON.parse(sessionStorage.cancelledProjects??'[]');cancelled.push(data);
              sessionStorage.cancelledProjects=JSON.stringify(cancelled);
              if(BROKEN)sessionStorage.createdProject=data.projectName;
              editor.reset();editor.hidden=true;
            }
            if(sessionStorage.createdProject){const row=projects.insertRow();const title=document.createElement('span');
              title.title=sessionStorage.createdProject;title.textContent=sessionStorage.createdProject;row.insertCell().append(title);}
            </script>
            """.replace("DATES",List.of("Period of Performance Start Date","Period of Performance End Date",
                    "Award Received Date","Environmental Clearance Date").stream()
                    .map(label->"<div><label>"+label+"</label><button type='button'>Select date</button></div>")
                    .collect(java.util.stream.Collectors.joining()))
                .replace("BROKEN",Boolean.toString(brokenCancel));
    }
    private void run(boolean project) throws Exception {
        var directory=Files.createTempDirectory("cancel-draft-test-");
        Map<String,String> properties=Map.of("qa.run.id","fixture12345","qa.proof.dir",directory.toString(),
                "grants.test.client","Fixture Client");
        Map<String,String> previous=new HashMap<>();
        try(var playwright=Playwright.create();var browser=playwright.chromium().launch(new BrowserType.LaunchOptions().setHeadless(true))) {
            properties.forEach((key,value)->{previous.put(key,System.getProperty(key));System.setProperty(key,value);});
            var page=browser.newPage();page.setDefaultTimeout(5000);boolean[] broken={false};
            page.route(java.util.regex.Pattern.compile(".*/dashboard/?$"),route->route.fulfill(new Route.FulfillOptions().setContentType("text/html").setBody(shell())));
            page.route("**/clients",route->route.fulfill(new Route.FulfillOptions().setContentType("text/html").setBody(clientPage(broken[0]&&!project))));
            page.route("**/projects",route->route.fulfill(new Route.FulfillOptions().setContentType("text/html").setBody(projectPage(broken[0]))));
            base.BaseTest action=project?new ProjectTest():new ClientsTest();
            var field=base.BaseTest.class.getDeclaredField("page");field.setAccessible(true);field.set(action,page);
            Runnable execute=()->{if(project)((ProjectTest)action).cancelFilledProjectForm();else ((ClientsTest)action).cancelFilledClientForm();};
            execute.run();
            String key=project?"cancelledProjects":"cancelledClients";
            var cancelled=com.google.gson.JsonParser.parseString(page.evaluate("key=>sessionStorage.getItem(key)",key).toString()).getAsJsonArray();
            Assert.assertEquals(cancelled.size(),2);
            for(var value:cancelled.get(0).getAsJsonObject().entrySet())Assert.assertFalse(value.getValue().getAsString().isBlank());
            Assert.assertNull(page.evaluate("sessionStorage.saveClicks"));
            Assert.assertNull(page.evaluate("sessionStorage.createdClient"));
            Assert.assertNull(page.evaluate("sessionStorage.createdProject"));
            page.evaluate("sessionStorage.clear()");
            broken[0]=true;
            // The same check must fail if the application mistakenly persists on Cancel.
            Assert.expectThrows(AssertionError.class,execute::run);
        } finally {
            previous.forEach((key,value)->{if(value==null)System.clearProperty(key);else System.setProperty(key,value);});
            try(var paths=Files.walk(directory)){for(var path:paths.sorted(Comparator.reverseOrder()).toList())Files.deleteIfExists(path);}
        }
    }
    @Test public void clientCancelFillsEveryFieldAndDetectsAccidentalCreation() throws Exception {run(false);}
    @Test public void projectCancelFillsMultipleFieldsAndDetectsAccidentalCreation() throws Exception {run(true);}
}
