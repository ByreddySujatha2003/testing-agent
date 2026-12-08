"""Browser-scoped report progress; messages are emitted only from verified results."""
import json
import re
from threading import RLock

class Progress:
    def __init__(self, operation, account):
        self.operation = operation
        self.account = account
        self.lock = RLock()
        self.events = []
        self.done = False
        self.report_workflow_id = None
        self.active_folder = None
        self.seen_waits = set()

    def set_workflow(self, workflow_id):
        with self.lock:
            self.report_workflow_id = workflow_id

    def emit(self, message, kind='status', key=None):
        with self.lock:
            if not isinstance(message, str) or not message or len(message) > 1000:
                return
            if key and any(event.get('key') == key for event in self.events):
                return
            self.events.append({'id': len(self.events)+1, 'kind': kind, 'message': message, 'key': key})

    def register(self, folder):
        with self.lock:
            self.active_folder = folder

    def snapshot(self):
        with self.lock:
            folder = self.active_folder
            if folder and not self.done and not (folder/'result.json').exists():
                path = folder/'steps.txt'
                try:
                    lines = path.read_text()[-32000:].splitlines() if path.is_file() else []
                except OSError:
                    lines = []
                for index, line in enumerate(lines):
                    if ' is not ready. Waiting before retrying this same report download.' in line:
                        key = str(folder.name)+':wait:'+str(index)
                        if key not in self.seen_waits:
                            self.seen_waits.add(key)
                            self.emit(line, key=key)
            return {'events':list(self.events), 'done':self.done, 'report_workflow_id':self.report_workflow_id}

def account(session):
    env=session.runner.environment()
    return session.runner._origin(env),env.get('GRANTS_EMAIL','').strip().casefold()

def begin(session, operation):
    if not isinstance(operation,str) or not re.fullmatch(r'[A-Za-z0-9_-]{10,80}',operation):
        return None
    context=Progress(operation,account(session))
    session.progress=context
    session.runner.progress_context=context
    return context

def snapshot(session,operation):
    context=getattr(session,'progress',None)
    if context is None or context.operation != operation or context.account != account(session):
        return {'events':[], 'done':False}
    return context.snapshot()
