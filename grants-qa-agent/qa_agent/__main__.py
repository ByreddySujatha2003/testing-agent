import argparse
import os

from .catalog import Catalog
from .chat import Chat
from .model_client import ModelClient
from .runner import Runner


def main():
    parser = argparse.ArgumentParser(description="Run existing Grants Playwright tests by suite ID or in chat.")
    parser.add_argument("request", nargs="?", help="Execute a single request or slash command.")
    parser.add_argument("--web", action="store_true", help="Serve the chat UI on this machine.")
    parser.add_argument("--visible-browser", action="store_true",
                        help="Show automation Chrome on this device (local web service only).")
    parser.add_argument("--port", type=int, default=8765, help="Port for the browser UI.")
    args = parser.parse_args()
    if args.visible_browser and not args.web:
        parser.error("--visible-browser requires --web and a local-only service")
    if args.web:
        if args.request:
            parser.error("--web opens an interactive UI and takes no single request")
        if not 1 <= args.port <= 65535:
            parser.error("--port must be between 1 and 65535")
        from .web import serve
        try:
            if args.visible_browser:
                serve(args.port, env=dict(os.environ, QA_WEB_VISIBLE_BROWSER="true", QA_REPORT_HEADLESS="false"))
            else:
                serve(args.port)
        except (OSError, ValueError) as error:
            parser.exit(1, f"Could not start the local UI on port {args.port}: {error}\n")
        return
    catalog = Catalog()
    runner = Runner(catalog)
    try:
        chat = Chat(catalog, runner, ModelClient(), env=runner.environment())
    except ValueError as error:
        parser.exit(1, f"{error}\n")
    if args.request:
        print(chat.turn(args.request.strip()))
        return
    print("Grants QA chat. Enter a request, /list for checks, or /help for commands.")
    while True:
        try:
            request = input("qa> ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            break
        if request in {"/quit", "/exit"}:
            break
        if request:
            print(chat.turn(request))


if __name__ == "__main__":
    main()
