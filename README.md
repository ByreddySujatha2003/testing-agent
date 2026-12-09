# Grants QA testing agent

The [Grants QA agent](grants-qa-agent/README.md) provides a browser and terminal chat for running the existing Java, Playwright, and TestNG checks. It supports Gemma and OpenAI for routing chat requests.

## Open on another laptop

Use an updated copy of this repository on each laptop and open the `testing-agent` folder in VS Code. The Java tests, page objects, and fixtures are included in [Grants-Automation-agent](Grants-Automation-agent). The runner uses that folder by default.

For local runs, install Python 3.10 or later, Java 17, Maven, Google Chrome, and the Chromium browser for Playwright Java. Use macOS or Linux for the runner, or run it inside WSL on Windows.

From the root of `testing-agent`, start the local agent on that laptop:

```sh
./start-local-agent.sh
```

Open [the local agent](http://127.0.0.1:8766) and sign in with your Grants account. Visible Chrome opens on that device at normal automation speed. Each laptop keeps its own browser sessions, credentials and results, even when the Grants login is the same. For natural-language routing, run Gemma locally on port 8090 or configure an approved `GEMMA_CHAT_URL`; the sidebar actions can run without a model connection.

The shared ngrok link executes on the server Mac and always uses background browsers. Visiting that shared link does not run Chrome on the visitor's laptop. To watch Chrome on your own device, run the local agent there. The local launcher removes public tunnel settings and uses a separate local results directory; it must not be exposed through a tunnel. See the [agent setup guide](grants-qa-agent/README.md) for prerequisites and local settings.

Keep local credentials, browser sessions, and test results on the laptop where the runner is configured.
