# Grants QA testing agent

The [Grants QA agent](grants-qa-agent/README.md) provides a browser and terminal chat for running the existing Java, Playwright, and TestNG checks. It supports Gemma and OpenAI for routing chat requests.

## Open on another laptop

Clone this repository and [Grants Automation](https://github.com/ByreddySujatha2003/grants-automation-backup) into the same parent directory. In VS Code, open the `testing-agent` folder.

For local runs, install Python 3.10 or later, Java 17, Maven, and the Chromium browser for Playwright Java. Use macOS or Linux for the runner, or run it inside WSL on Windows.

From the root of `testing-agent`, point the agent at the Java checkout and set your local QA origin.

```sh
export GRANTS_REPO="$(cd ../grants-automation-backup && pwd)"
export GRANTS_URL='https://qa.example.test'
cd grants-qa-agent
python3 -m qa_agent --web
```

Open [Grants QA](http://127.0.0.1:8765) and choose **Use my Grants account** to sign in. For the configured QA account, provide `GRANTS_EMAIL`, `GRANTS_PASSWORD`, and, for project checks, `GRANTS_TEST_CLIENT` in your local configuration. See the [agent setup guide](grants-qa-agent/README.md) for model configuration and local test commands.

Keep local credentials, browser sessions, and test results on the laptop where the runner is configured.
