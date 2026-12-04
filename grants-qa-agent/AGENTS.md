# Grants QA agent workspace

The agent is a local Python application with terminal and browser chat in this folder. Its source suite is the Java 17, Playwright and TestNG checkout at `~/eclipse-workspace/Grants-Automation`, configurable with `GRANTS_REPO`. That checkout has independent working changes.

Run the CLI with `python3 -m qa_agent` or the browser UI with `python3 -m qa_agent --web` from this folder. Run offline checks with `python3 -m unittest discover -s tests -v`. The runner stages the Maven inputs and Java pilot integration for each execution. `qa_agent/catalog.json` maps stable IDs to TestNG methods, and `target/qa-agent` holds local results and authentication state. The plan is `QA_AGENT_PLAN.md` in the Java checkout.

Gemma and OpenAI share the model client interface. The model sees the public catalog and sanitized intent. Catalog validation, Maven arguments, credentials, reports, and final verdicts belong to the local application.
