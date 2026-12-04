"""Stage the Java pilot from the live source checkout."""

import re
import shutil
import xml.etree.ElementTree as ET
from pathlib import Path

JAVA_OVERLAY = Path(__file__).resolve().parents[1] / "java"
SOURCE = Path("src/test/java")
OVERLAYS = {
    "BaseTest.java": "base", "AuthenticatedBaseTest.java": "base",
    "QaEnvironment.java": "base", "AuthSetup.java": "tests",
}
TEST_EXTENSIONS = {
    "tests/ProjectTest.java": "project-rename.inc",
    "tests/ClientsTest.java": "client-create.inc",
    "tests/ProfileTest.java": "profile-update.inc",
}


def replace_once(source, old, new):
    if source.count(old) != 1:
        raise ValueError("A Java pilot integration point changed in the source checkout.")
    return source.replace(old, new, 1)


def stage_checkout(repo, workspace):
    pom = ET.parse(repo / "pom.xml")
    namespace = "http://maven.apache.org/POM/4.0.0"
    ET.register_namespace("", namespace)
    root = pom.getroot()

    def element(parent, name):
        tag = f"{{{namespace}}}{name}"
        existing = parent.find(tag)
        return existing if existing is not None else ET.SubElement(parent, tag)

    plugins = element(element(root, "build"), "plugins")
    plugin = next((node for node in plugins
                   if node.findtext(f"{{{namespace}}}artifactId") == "maven-surefire-plugin"), None)
    if plugin is None:
        plugin = ET.SubElement(plugins, f"{{{namespace}}}plugin")
    element(plugin, "groupId").text = "org.apache.maven.plugins"
    element(plugin, "artifactId").text = "maven-surefire-plugin"
    element(plugin, "version").text = "3.2.5"
    element(element(root, "properties"), "surefire.reportsDirectory").text = "${project.build.directory}/surefire-reports"
    element(element(plugin, "configuration"), "reportsDirectory").text = "${surefire.reportsDirectory}"
    pom.write(workspace / "pom.xml", encoding="utf-8", xml_declaration=True)

    resources = repo / "src/test/resources"
    if resources.is_dir():
        shutil.copytree(resources, workspace / "src/test/resources")
    stock = repo / SOURCE
    for file in sorted(stock.rglob("*.java")):
        name = file.relative_to(stock).as_posix()
        source = file.read_text()
        source = re.sub(r'(navigate|hasURL)\("https?:(?://)?[^/" ]+(/[^?" ]*)"\)',
                        r'\1(base.QaEnvironment.url("\2"))', source)
        if name == "tests/LoginTest.java":
            patch = (JAVA_OVERLAY / "LoginTest.java").read_text()
            method = re.search(r'public void validLogin\(\) \{.*?\n    }', patch, re.DOTALL)
            replacement = method.group().replace("QaEnvironment.", "base.QaEnvironment.")
            source, count = re.subn(r'public void validLogin\(\) \{.*?\n\s*}', replacement, source, count=1,
                                    flags=re.DOTALL)
            if count != 1:
                raise ValueError("The valid sign-in integration point changed.")
            if not re.search(r"\bvoid\s+openforgotPassword\s*\(", source):
                source = re.sub(r"(\bvoid\s+)forgotPasswordButton(\s*\()",
                                r"\g<1>openforgotPassword\2", source, count=1)
            for field, variable, sample in (("email", "GRANTS_EMAIL", "qa-user@example.test"),
                                            ("pass", "GRANTS_PASSWORD", "ExamplePassword123!")):
                source = re.sub(rf'String\s+{field}\s*=\s*"[^"]*";',
                                f'String {field}=System.getenv().getOrDefault("{variable}", "{sample}");',
                                source, count=1)
        if name == "tests/UpdatePasswordTest.java":
            source = re.sub(r'String\s+currentpass\s*=\s*"[^"]*";',
                            'String currentpass=System.getenv().getOrDefault("GRANTS_PASSWORD", "VisibilityExample123!");',
                            source, count=1)
        if name == "tests/DashboardTest.java":
            source = re.sub(r"(?m)^class DashboardTest\b", "public class DashboardTest", source, count=1)
            if not re.search(r"\bDashboardTest\s*\(\s*\)\s*\{", source):
                source = re.sub(r"(class DashboardTest[^{]*\{)",
                                r"\1\n    public DashboardTest() {}\n", source, count=1)
        if name == "pages/DashboardPage.java":
            source = re.sub(r'setName\("Welcome back, [^"]+"\)',
                            'setName(Pattern.compile("^Welcome back,"))', source)
        if name == "pages/ProjectPage.java":
            source = source.replace(
                "page.getByTitle(projname)",
                "page.getByTitle(projname, new Page.GetByTitleOptions().setExact(true))",
            )
            source = replace_once(
                source,
                'new Page.GetByRoleOptions().setName("Delete").setExact(true)).click();',
                'new Page.GetByRoleOptions().setName("Delete").setExact(true))'
                '.and(page.locator(":not([title=\'Delete Project\'])")).click();',
            )
            source = replace_once(
                source,
                'page.getByLabel("Choose the year").selectOption(yy);\n'
                '\t    page.getByLabel("Choose the month").selectOption(mm);\n'
                '\t    page.getByRole(AriaRole.GRIDCELL).filter(new Locator.FilterOptions()'
                '.setHas(page.getByRole(AriaRole.BUTTON,new Page.GetByRoleOptions().setName(dd)))).click();',
                'Locator calendar = page.locator("[role=\'dialog\'][data-state=\'open\']")\n'
                '            .filter(new Locator.FilterOptions().setHas(page.getByLabel("Choose the year")));\n'
                '        calendar.getByLabel("Choose the year").selectOption(yy);\n'
                '        calendar.getByLabel("Choose the month").selectOption(mm);\n'
                '        calendar.getByRole(AriaRole.GRIDCELL).getByRole(AriaRole.BUTTON)\n'
                '            .filter(new Locator.FilterOptions().setHasText(Pattern.compile("^" + dd + "$"))).click();',
            )
        if name in TEST_EXTENSIONS:
            closing_brace = source.rindex("}")
            extension = (JAVA_OVERLAY / TEST_EXTENSIONS[name]).read_text()
            source = source[:closing_brace] + extension + source[closing_brace:]
        if name == "utils/ExtentManager.java":
            source = replace_once(source, '"test-output/ExtentReport.html"',
                                  'System.getProperty("qa.extent.report", "test-output/ExtentReport.html")')
        if name == "utils/ScreenshotUtil.java":
            source = replace_once(source, '"test-output/screenshots/"',
                                  'System.getProperty("qa.screenshot.dir", "test-output/screenshots") + "/"')
        destination = workspace / SOURCE / name
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_text(source)

    for name, package in OVERLAYS.items():
        destination = workspace / SOURCE / package / name
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_text((JAVA_OVERLAY / name).read_text())
