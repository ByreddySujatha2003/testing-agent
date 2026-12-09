package tests;

import com.microsoft.playwright.*;
import java.nio.file.*;
import java.util.*;
import org.testng.Assert;
import org.testng.annotations.Test;

public class ProfileUpdateTest {
    @Test public void generatedPhoneAndSuffixPersistWithoutChangingIdentity() throws Exception {
        Map<String,String> values=new HashMap<>(Map.of("firstName","Fixture first", "lastName","Fixture surname24",
                "email","fixture@example.test", "phone","(202) 555-0100"));
        String html="""
            <button></button><button></button><button></button>
            <button onclick="editor.hidden=false">Profile</button>
            <div id="editor" hidden><input id="firstName"><input id="lastName"><input id="email">
              <input id="phone" aria-label="(123) 456-7890"><button onclick="save()">Update Profile</button>
              <button onclick="cancelEdit()">Cancel</button><p id="notice"></p></div>
            <script>
            const state=STATE;
            for(const key of Object.keys(state))document.getElementById(key).value=state[key];
            function cancelEdit(){
              const changes=Object.fromEntries(Object.keys(state).map(key=>[key,document.getElementById(key).value]));
              const cancelled=JSON.parse(sessionStorage.cancelledProfiles??'[]');cancelled.push(changes);
              sessionStorage.cancelledProfiles=JSON.stringify(cancelled);editor.hidden=true;
            }
            async function save(){
              const data=Object.fromEntries(Object.keys(state).map(key=>[key,document.getElementById(key).value]));
              const response=await fetch('/profile',{method:'POST',body:JSON.stringify(data)});
              if(response.ok)notice.textContent='Profile updated successfully!';
            }
            </script>
            """;
        var directory=Files.createTempDirectory("profile-update-test-");
        String previous=System.getProperty("qa.profile.last.name.dir");
        System.setProperty("qa.profile.last.name.dir",directory.toString());
        try(var playwright=Playwright.create();var browser=playwright.chromium().launch(new BrowserType.LaunchOptions().setHeadless(true))) {
            var page=browser.newPage();
            page.route("**/dashboard*",route->route.fulfill(new Route.FulfillOptions().setContentType("text/html")
                    .setBody(html.replace("STATE",new com.google.gson.Gson().toJson(values)))));
            page.route("**/profile",route->{
                @SuppressWarnings("unchecked") Map<String,String> submitted=new com.google.gson.Gson().fromJson(route.request().postData(),Map.class);
                boolean valid=submitted.get("phone").matches("\\(202\\) 555-01[0-9]{2}");
                if(valid)values.putAll(submitted);
                route.fulfill(new Route.FulfillOptions().setStatus(valid?200:422).setBody("{}"));
            });
            ProfileTest action=new ProfileTest();
            var field=base.BaseTest.class.getDeclaredField("page");field.setAccessible(true);field.set(action,page);
            String oldPhone=values.get("phone"),oldName=values.get("lastName");
            for(int attempt=0;attempt<2;attempt++) {
                action.updateGeneratedProfileDetails();
                Assert.assertNotEquals(values.get("phone"),oldPhone);
                Assert.assertNotEquals(values.get("lastName"),oldName);
                Assert.assertTrue(values.get("lastName").matches("Fixture surname[0-9]{2}"));
                Assert.assertEquals(values.get("firstName"),"Fixture first");
                Assert.assertEquals(values.get("email"),"fixture@example.test");
                oldPhone=values.get("phone");oldName=values.get("lastName");
            }
            Map<String,String> original=new HashMap<>(values);
            action.cancelFilledProfileForm();
            Assert.assertEquals(values,original);
            var canceled=new com.google.gson.JsonParser().parse(page.evaluate("sessionStorage.cancelledProfiles").toString()).getAsJsonArray();
            Assert.assertEquals(canceled.size(),2);
            var draft=canceled.get(0).getAsJsonObject();
            Assert.assertNotEquals(draft.get("firstName").getAsString(),original.get("firstName"));
            Assert.assertNotEquals(draft.get("lastName").getAsString(),original.get("lastName"));
            Assert.assertNotEquals(draft.get("phone").getAsString(),original.get("phone"));

        } finally {
            if(previous==null)System.clearProperty("qa.profile.last.name.dir");else System.setProperty("qa.profile.last.name.dir",previous);
            try(var paths=Files.walk(directory)){for(var path:paths.sorted(Comparator.reverseOrder()).toList())Files.deleteIfExists(path);}
        }
    }
}
