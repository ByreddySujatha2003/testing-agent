"""Conversational report choices scoped to one browser and selected account."""

import re
from collections import Counter
import time
import uuid

from .report_runs import REPORT_METHODS, SEMIANNUAL_IDS, SEMIANNUAL_TYPES, generated_report_fields
from .report_workflow import WORKFLOW_ID, run_workflow

REPORT_ACTIONS=(*REPORT_METHODS,WORKFLOW_ID)


def requested_report(catalog, message):
    text = message.strip().casefold().rstrip('.?!')
    if text.startswith('/run '):
        suite_id = text.split(maxsplit=1)[1]
        return suite_id if suite_id in REPORT_ACTIONS else None
    for suite_id in REPORT_ACTIONS:
        suite = catalog.require(suite_id)
        if text in {label.casefold().rstrip('.?!') for label in [suite['title'], *suite['aliases']]}:
            return suite_id
    for pattern, suite_id in (
        (r'(?:complete|create|fill|test|check)(?: a| the)? baseline(?: report)?', 'report.baseline.create'),
        (r'(?:complete|create|fill|test|check)(?: the)? semi[ -]?annual(?: reports?)?', 'report.semiannual.create'),
        (r'(?:complete|create|fill|test|check)(?: a| the)? semi[ -]?annual technical(?: report)?', 'report.technical.create'),
        (r'(?:complete|create|fill|test|check)(?: a| the)? semi[ -]?annual financial(?: report)?', 'report.financial.create'),
        (r'(?:create|fill|save)(?: an| the)? annual(?: report)?(?: draft)?', 'report.annual.draft'),
    ):
        if re.fullmatch(pattern, text):
            return suite_id
    return None


class ReportFlow:
    def __init__(self, handler, session):
        self.h = handler
        self.s = session

    def prompt(self, action, phase, text, *options):
        return self.h._client_action_prompt(self.s, action, phase, text, *options)

    def account(self):
        return self.h._selected_account(self.s, self.s.runner.environment())

    def start(self, suite_id):
        self.s.require_selected_account()
        self.s.client_choice = None
        self.s.client_action = None
        self.s.runner.begin_report_session(self.s.browser_id)
        result = self.s.runner.list_selectable_clients(self.s.browser_id)
        if result['outcome'] != 'passed':
            self.s.runner.end_report_session()
            return {'reply': result['detail'], 'client_action_resolved': True, 'report_form_closed': True}
        action = {'kind': 'report', 'suite_id': suite_id, 'account': self.account(),
                  'clients': self.h._client_options(result.get('client_candidates', []), 'reports')}
        return self.clients(action) | {'report_form_closed': True}

    def clients(self, action, notice=''):
        if not action['clients']:
            self.s.client_action = None
            self.s.runner.end_report_session()
            return {'reply': 'This Grants account has no clients. Create a client first.', 'client_action_resolved': True}
        reply = self.prompt(action, 'report-client', notice + 'Which client should I use for Reports?', 'Cancel')
        reply['client_action'].update(clients=action['clients'], multiple=False)
        return reply

    def projects(self, action, notice=''):
        reply = self.prompt(action, 'report-project', notice + f"Which project in {action['client']} should I use?", 'Cancel')
        reply['client_action'].update(projects=action['projects'], choice_label='Projects for this client')
        return reply

    def no_projects(self, action, notice=''):
        return self.prompt(action, 'report-no-projects',
                           notice + f"No projects for this client: {action['client']}.",
                           'Create project for this client', 'Switch client', 'Cancel')

    def load_projects(self, action, notice=''):
        result = self.s.runner.list_projects(action['client'], self.s.browser_id)
        if result['outcome'] != 'passed':
            return self.clients(action, notice + result['detail'] + '\n\n')
        action['project_candidates'] = result.get('project_candidates', [])
        self.project_choices(action)
        return self.projects(action, notice) if action['project_candidates'] else self.no_projects(action, notice)

    def create_project(self, action):
        client = action['client']
        result = self.s.runner.project_form_options(client, self.s.browser_id)
        if result['outcome'] != 'passed' or 'project_options' not in result:
            return self.no_projects(action, result['detail'] + '\n\n')
        continuation = {key: action[key] for key in ('account', 'suite_id', 'client', 'clients')}
        project_action = {'kind': 'project', 'account': action['account'], 'selected': [client],
                          'project_options': result['project_options'], 'report_return': continuation}
        return self.h._show_project_choices(self.s, project_action)

    def resume_after_project(self, continuation, project=None):
        self.s.runner.begin_report_session(self.s.browser_id)
        action = {'kind': 'report', **continuation}
        if project is None:
            return self.load_projects(action, 'Project creation canceled.\n\n')
        action.update(project=project, project_candidates=[{'name': project}],
                      projects=[{'name': project, 'reason': ''}])
        return self.load_options(action)

    @staticmethod
    def submitted_reason(suite_id, status):
        kind = SEMIANNUAL_TYPES.get(suite_id)
        if kind and status.get(kind.lower()) and all(period.get('submitted') for period in status[kind.lower()]):
            return kind + ' report already submitted.'
        if suite_id == 'report.baseline.create' and status.get('baseline_submitted'):
            return 'Baseline already submitted.'
        if suite_id == 'report.annual.draft' and status.get('annual') and all(p.get('submitted') for p in status['annual']):
            return 'Annual report already submitted.'
        if suite_id == 'report.semiannual.create' and all(status.get(kind) for kind in ('technical', 'financial')) and all(
                p.get('submitted') for kind in ('technical', 'financial') for p in status[kind]):
            return 'Semiannual technical and financial reports already submitted.'
        return ''

    def project_choices(self, action, refresh=False):
        counts = Counter(p['name'] for p in action['project_candidates'])
        cache = action.setdefault('project_status', {})
        projects = []
        for project in action['project_candidates']:
            name = project['name']
            reason = 'More than one project has this name.' if counts[name] > 1 else ''
            status = cache.get(name, project)
            inspect_report = action['suite_id'] in SEMIANNUAL_IDS | {'report.annual.draft'} or (
                action['suite_id'] == 'report.baseline.create' and (refresh or not status.get('baseline_submitted')))
            if not reason and inspect_report and (refresh or name not in cache):
                result = self.s.runner.report_options(action['client'], name, self.s.browser_id)
                if result['outcome'] != 'passed' or 'report_data' not in result:
                    projects.append({'name': name, 'reason': 'Report status could not be checked. Reopen this report action to retry.'})
                    continue
                status = cache[name] = result['report_data']
            reason = reason or self.submitted_reason(action['suite_id'], status)
            projects.append({'name': name, 'reason': reason})
        action['projects'] = projects

    def actions(self, action):
        if action.get('project_continuation'):
            status = action['report_options']
            choices = {}
            if not status.get('baseline_submitted'):
                choices['Baseline report'] = ('report.baseline.create', None)
            for kind, suite_id in (('Technical', 'report.technical.create'),
                                   ('Financial', 'report.financial.create'), ('Annual', 'report.annual.draft')):
                if any(not period.get('submitted') for period in status.get(kind.lower(), [])):
                    choices[kind + ' report'] = (suite_id, kind)
            action['report_choices'] = choices
            scope = action['client'] + ' → ' + action['project']
            text = ('Which remaining report should I work on for ' + scope + '?' if choices else
                    'There are no remaining reports available to create for ' + scope + '.')
            return self.prompt(action, 'report-action', action.pop('menu_notice', '') + text,
                               *choices, 'Choose another project', 'Cancel')
        labels = [self.s.chat.catalog.require(suite_id)['title'] for suite_id in REPORT_ACTIONS
                  if self.s.chat.catalog.require(suite_id).get('listed', True)]
        return self.prompt(action, 'report-action', f"What should I do in Reports for {action['project']}?", *labels, 'Cancel')

    def other_reports(self, previous, notice=''):
        if not previous.get('client') or not previous.get('project'):
            return self.start(None)
        # Keep the chosen project, but never reuse another report's inputs, period, or resume state.
        action = {key: previous[key] for key in ('kind', 'account', 'client', 'project')}
        action.update(suite_id=None, project_continuation=True, menu_notice=notice)
        result = self.s.runner.report_options(action['client'], action['project'], self.s.browser_id)
        if result['outcome'] != 'passed' or 'report_data' not in result:
            return self.prompt(action, 'report-menu-unavailable',
                               result['detail'] + '\nThe selected project is still ' + action['client'] + ' → ' + action['project'] + '.',
                               'Choose another report', 'Choose another project', 'Cancel')
        action['report_options'] = result['report_data']
        return self.actions(action) | {'report_form_closed': True}

    def load_options(self, action):
        result = self.s.runner.report_options(action['client'], action['project'], self.s.browser_id)
        if result['outcome'] != 'passed' or 'report_data' not in result:
            if action.get('project_continuation'):
                return self.prompt(action, 'report-menu-unavailable', result['detail'] +
                                   '\nThe selected project is still ' + action['client'] + ' → ' + action['project'] + '.',
                                   'Choose another report', 'Choose another project', 'Cancel')
            return self.projects(action, result['detail'] + '\n\n')
        action['report_options'] = result['report_data']
        action.setdefault('project_status', {})[action['project']] = result['report_data']
        reason = self.submitted_reason(action['suite_id'], result['report_data'])
        kind = SEMIANNUAL_TYPES.get(action['suite_id']) or action.get('report_kind')
        if action.get('project_continuation') and kind and not any(
                not p.get('submitted') for p in result['report_data'].get(kind.lower(), [])):
            reason = 'No remaining ' + kind.lower() + ' reports are available for this project.'
        if reason:
            if action.get('project_continuation'):
                return self.other_reports(action, reason + '\n\n')
            self.project_choices(action)
            return self.projects(action, reason + '\n\n')
        return self.prepare(action)

    def prepare(self, action):
        suite_id = action['suite_id']
        if not suite_id:
            return self.actions(action)
        if suite_id in {'report.details.verify', 'report.upload.attachment'}:
            return self.execute(action, {})
        if suite_id in SEMIANNUAL_IDS | {'report.annual.draft'}:
            if not action['report_options'].get('baseline_submitted'):
                action['after_baseline'] = suite_id
                return self.prompt(action, 'report-baseline-needed',
                                   'This project needs a submitted baseline before these reports can be filled.',
                                   'Complete baseline first', 'Choose another project', 'Cancel')
            if suite_id in SEMIANNUAL_IDS:
                if suite_id in SEMIANNUAL_TYPES:
                    return self.periods(action, SEMIANNUAL_TYPES[suite_id])
                if action.get('report_kind') in {'Technical', 'Financial'}:
                    return self.periods(action, action['report_kind'])
                return self.prompt(action, 'report-type', 'Which semiannual report should I fill?', 'Technical', 'Financial', 'Cancel')
            return self.periods(action, 'Annual')
        return self.details(action)

    def periods(self, action, kind, notice=''):
        source = action['report_options'].get(kind.lower(), [])
        if not source:
            return self.prompt(action, 'report-no-periods',
                               f'{notice}Grants shows no {kind.lower()} reporting periods for this project.',
                               'Choose another report', 'Choose another project', 'Cancel')
        choices = []
        labels = Counter(kind + ' — ' + p['period'] for p in source)
        action['periods'] = {}
        for period in source:
            label = kind + ' — ' + period['period']
            reason = kind + ' report already submitted.' if period.get('submitted') else ('More than one reporting period matches.' if labels[label] > 1 else '')
            choices.append({'name': label, 'reason': reason, 'note': period.get('status', '')})
            action['periods'][label] = period
        action['unavailable_periods'] = {p['name'] for p in choices if p['reason']}
        reply = self.prompt(action, 'report-period', notice + 'Which reporting period should I use?', 'Cancel')
        reply['client_action'].update(projects=choices, choice_label='Reporting periods for this project')
        return reply

    def details(self, action):
        suite_id = action['suite_id']
        if suite_id == 'report.upload.attachment':
            return self.execute(action, {})
        note = 'Required report sections, contact details, and certification use auto-generated test values.'
        if suite_id in {'report.baseline.create', WORKFLOW_ID}:
            note += ' A missing environmental clearance date is selected after the project start date and before its end date.'
        return self.prompt(action, 'report-details',
                           f"Auto-generate values for the report on {action['project']}?\n{note}",
                           'Auto-generate values', 'Cancel')

    def execute(self, action, fields):
        action['fields'] = fields
        if action['suite_id'] == WORKFLOW_ID:
            workflow_id = action.setdefault('report_workflow_id', uuid.uuid4().hex)
            progress = getattr(self.s.runner, 'progress_context', None)
            if progress:
                progress.set_workflow(workflow_id)
            workflow=run_workflow(self.s.runner,action['client'],action['project'],fields,self.s.browser_id,
                                  action.get('workflow_resume'),action.get('report_options'))
            action['workflow_resume']=workflow['resume']
            self.s.chat.last_runs=workflow['runs']
            failure=workflow['failure']
            if failure:
                reply=failure.get('detail','The report action could not finish.')
                response=self.prompt(action,'report-retry',reply+'\nRetry continues on this same client and project.',
                                     'Retry failed step','Choose another report','Cancel')
            else:
                reply='Grants reporting workflow completed for '+action['client']+' → '+action['project']+'.\n'+'\n'.join(('Baseline completed.', 'Semiannual technical completed.', 'Semiannual financial completed.', 'Annual completed.'))
                response=self.prompt(action,'report-done',reply,'Choose another report','Choose another project','Cancel')
                action.pop('workflow_resume',None)
                response['report_workflow_completed'] = True
            response['report_workflow_id'] = workflow_id
            response['report_form_closed']=True
            return response
        progress=getattr(self.s.runner,'progress_context',None)
        if progress:progress.emit('Working on the selected report for '+action['project']+'…')
        run_id = self.s.runner.run_report(action['suite_id'], action['client'], action['project'], fields,
                                          action.get('period'), self.s.browser_id, action.get('completed_steps', []))
        self.s.chat.last_runs = [run_id]
        result = self.s.chat.get_result(run_id)
        reply = self.s.chat.command('/result ' + run_id)
        if result.get('stage') == 'submitted':
            response = self.load_options(action)
            response['report_form_closed'] = True
            return response
        if result['outcome'] != 'passed':
            action['completed_steps'] = result.get('report_data', {}).get('completed_steps', [])
            phase = self.prompt(action, 'report-retry', reply + '\nRetry continues on this same client and project.',
                                'Retry failed step', 'Choose another report', 'Cancel')
            phase['report_form_closed'] = True
            return phase
        suite_id = action['suite_id']
        period = action.get('period') or {}
        period_label = period.get('period', '')
        year = period.get('year', '')
        if year and year not in period_label:
            period_label += ' ' + year
        if suite_id == 'report.baseline.create':
            reply = 'Baseline completed.'
        elif suite_id in SEMIANNUAL_IDS:
            reply = 'Semiannual ' + period['type'].lower() + ' report for ' + period_label + ' completed.'
        elif suite_id == 'report.annual.draft':
            reply = 'Annual report for ' + period_label + ' completed and downloaded.'
        elif suite_id == 'report.upload.attachment':
            operation = result.get('report_data', {}).get('attachment_operation')
            reply = 'SF424C file replaced.' if operation == 'replaced' else 'SF424C file uploaded.'
        if progress:
            progress.emit('The selected report action completed.')
        action.pop('completed_steps', None)
        if action.get('after_baseline') and action['suite_id'] == 'report.baseline.create':
            action['suite_id'] = action.pop('after_baseline')
            response = self.load_options(action)
            response['reply'] = reply + '\n\n' + response['reply']
        else:
            response = self.prompt(action, 'report-done', reply,
                                   'Choose another report', 'Choose another project', 'Cancel')
        response['report_form_closed'] = True
        return response

    def advance(self, action, payload):
        self.s.require_selected_account()
        if action['account'] != self.account() or time.monotonic() >= action['expires']:
            self.s.client_action = None
            self.s.runner.end_report_session()
            raise ValueError('Start the report action again for the selected account.')
        token = payload.get('client_action')
        if token is not None and token != action['token']:
            raise ValueError('Use the latest report choices.')
        text = payload.get('message', '').strip()
        answer = text.casefold()
        if answer in {'cancel', 'cancel report'}:
            self.s.client_action = None
            self.s.runner.end_report_session()
            return {'reply': 'Report action canceled.', 'client_action_resolved': True, 'report_form_closed': True}
        if answer == 'choose another project':
            return self.start(action['suite_id'])
        if answer == 'choose another report':
            return self.other_reports(action)
        phase = action['phase']
        if phase == 'report-no-projects':
            if answer == 'create project for this client':
                return self.create_project(action)
            if answer == 'switch client':
                return self.start(action['suite_id'])
            return self.no_projects(action)
        if phase == 'report-client':
            if answer == 'create project for this client':
                names = payload.get('client_names', [])
                creatable = {client['name'] for client in action['clients'] if client.get('can_create_project')}
                if (isinstance(names, list) and len(names) == 1 and isinstance(names[0], str)
                        and names[0] in creatable):
                    selected = {key: action[key] for key in ('kind', 'account', 'suite_id', 'clients')}
                    selected['client'] = names[0]
                    return self.create_project(selected)
                return self.clients(action, 'Choose Create project beside the client you want.\n\n')
            names = payload.get('client_names', [text])
            allowed = {c['name'] for c in action['clients'] if not c['reason']}
            if not isinstance(names, list) or len(names) != 1 or not isinstance(names[0], str) or names[0] not in allowed:
                return self.clients(action, 'Choose one available client.\n\n')
            if action.get('client') != names[0]:
                for key in ('project_status', 'project', 'report_options', 'period', 'completed_steps'):
                    action.pop(key, None)
            action['client'] = names[0]
            return self.load_projects(action)
        if phase == 'report-project':
            names = payload.get('project_names', [text])
            allowed = {p['name'] for p in action['projects'] if not p['reason']}
            if not isinstance(names, list) or len(names) != 1 or not isinstance(names[0], str) or names[0] not in allowed:
                return self.projects(action, 'Choose one available project.\n\n')
            action['project'] = names[0]
            return self.load_options(action)
        if phase == 'report-action':
            if action.get('project_continuation'):
                choice = next((value for label, value in action['report_choices'].items() if label.casefold() == answer), None)
                if not choice:
                    return self.actions(action)
                action['suite_id'], action['report_kind'] = choice
                return self.load_options(action)
            suite_id = requested_report(self.s.chat.catalog, text)
            if suite_id:
                action['suite_id'] = suite_id
                action.pop('period', None)
                return self.load_options(action)
            return self.actions(action)
        if phase == 'report-baseline-needed' and answer == 'complete baseline first':
            action['suite_id'] = 'report.baseline.create'
            return self.details(action)
        if phase == 'report-type' and answer in {'technical', 'financial'}:
            return self.periods(action, answer.title())
        if phase == 'report-period':
            names = payload.get('project_names', [text])
            if isinstance(names, list) and len(names) == 1 and isinstance(names[0], str) and names[0] in action['periods'] and names[0] not in action.get('unavailable_periods', set()):
                action['period'] = action['periods'][names[0]]
                return self.details(action)
            return self.periods(action, next(iter(action['periods'].values()))['type'], 'Choose one available period.\n\n')
        if phase == 'report-details':
            if answer in {'auto-generate values', 'auto', 'auto generate', 'use sample workbook'}:
                return self.execute(action, generated_report_fields())
            return self.details(action)
        if phase == 'report-retry' and answer == 'retry failed step':
            return self.execute(action, action['fields'])
        return self.prompt(action, phase, 'Use the report choices above, or choose another report.', 'Choose another report', 'Cancel')


def request_report(handler, session, payload):
    message = payload.get('message', '')
    if not isinstance(message, str):
        return None
    action = session.client_action
    flow = ReportFlow(handler, session)
    is_report = isinstance(action, dict) and action.get('kind') == 'report'
    suite_id = requested_report(session.chat.catalog, message)
    generic = message.strip().casefold() in {'reports', 'open reports', 'fill reports', 'create report'}
    if suite_id or generic:
        if is_report and payload.get('client_action') is not None:
            if payload['client_action'] != action['token']:
                raise ValueError('Use the latest report choices.')
            if action['phase'] == 'report-action' and suite_id:
                return flow.advance(action, payload)
        return flow.start(suite_id)
    if is_report:
        if message.startswith('/'):
            session.client_action = None
            session.runner.end_report_session()
            return None
        return flow.advance(action, payload)
    if payload.get('client_action') and not isinstance(action, dict):
        return None
    return None


def submit_report_form(handler, session, payload):
    raise ValueError('Reports use auto-generated values. Open the report action and choose Auto-generate values.')
