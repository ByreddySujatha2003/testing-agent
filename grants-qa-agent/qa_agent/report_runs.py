"""Selected-project report actions; browser choices stay outside model prompts."""

import base64
from datetime import date
import io
import json
import re
import secrets
import zipfile

SEMIANNUAL_TYPES = {'report.technical.create': 'Technical', 'report.financial.create': 'Financial'}
SEMIANNUAL_IDS = {'report.semiannual.create', *SEMIANNUAL_TYPES}

REPORT_METHODS = {
    'report.details.verify': 'verifyProjectDetails',
    'report.baseline.create': 'completeBaseline',
    'report.semiannual.create': 'completeSemiannual',
    'report.technical.create': 'completeSemiannual',
    'report.financial.create': 'completeSemiannual',
    'report.annual.draft': 'completeAnnual',
    'report.upload.attachment': 'checkAttachment',
}

REPORT_OPTIONS = {
    'id': 'report.options.read', 'class': 'tests.ReportActionsTest',
    'method': 'describeReports', 'invocations': 1, 'auth': 'credentials',
    'verifies': 'Read the selected project’s available reports and reporting periods.',
    'assertion': 'The available reports could not be read from the selected project.',
}


def generated_report_fields():
    return {'name_title': 'Report Contact', 'telephone': f'(202) 555-01{secrets.randbelow(100):02d}',
            'email': 'report@example.com', 'cert_date': date.today().isoformat(),
            'signature': 'Report Contact'}


def validated_report_fields(fields):
    result = {}
    for key in ('name_title', 'telephone', 'email', 'cert_date', 'signature'):
        value = fields.get(key, '')
        if not isinstance(value, str) or not value.strip() or len(value) > 254 or any(c in value for c in '\x00\r\n'):
            raise ValueError('Complete the report certification fields.')
        result[key] = value.strip()
    digits = re.sub(r'\D', '', result['telephone'])
    if len(digits) != 10:
        raise ValueError('Enter a ten-digit US telephone number.')
    result['telephone'] = f'({digits[:3]}) {digits[3:6]}-{digits[6:]}'
    if not re.fullmatch(r'[^\s@]+@[^\s@]+\.[^\s@]+', result['email']) or result['email'].lower().endswith(('.test', '.invalid', '.localhost')):
        raise ValueError('Enter a valid report email, such as report@example.com.')
    for key in ('cert_date',):
        try:
            if date.fromisoformat(result[key]).isoformat() != result[key]:
                raise ValueError
        except ValueError:
            raise ValueError('Choose valid report dates.') from None
    return result


def report_options(runner, client, project, browser_id):
    fields = {'client': runner._client_name(client), 'project': runner._client_name(project, 'project name')}
    return runner.get_run_result(runner._run(REPORT_OPTIONS, browser_id=browser_id, report_fields=fields))


def run_report(runner, suite_id, client, project, fields, period, browser_id, completed=(), *, allow_submitted=False, annual_draft_only=False):
    if suite_id not in REPORT_METHODS:
        raise ValueError('Choose a report action from Reports.')
    scope = {'client': runner._client_name(client), 'project': runner._client_name(project, 'project name')}
    if suite_id in SEMIANNUAL_IDS | {'report.baseline.create', 'report.annual.draft'}:
        scope.update(validated_report_fields(fields))
    if suite_id in SEMIANNUAL_IDS | {'report.annual.draft'}:
        if not isinstance(period, dict) or period.get('type') not in {'Technical', 'Financial', 'Annual'}:
            raise ValueError('Choose an available reporting period.')
        expected = ({'Annual'} if suite_id == 'report.annual.draft' else
                    {SEMIANNUAL_TYPES[suite_id]} if suite_id in SEMIANNUAL_TYPES else {'Technical', 'Financial'})
        if period['type'] not in expected:
            raise ValueError('Choose a period for this report type.')
        for key in ('period', 'year'):
            value = period.get(key, '')
            if not isinstance(value, str) or len(value) > 60 or any(c in value for c in '\x00\r\n'):
                raise ValueError('Choose an available reporting period.')
            scope[key] = value
        if not scope['period'] or (scope['year'] and not re.fullmatch(r'\d{4}', scope['year'])):
            raise ValueError('Choose an available reporting period.')
        scope['type'] = period['type']
    allowed_steps = {'Milestones', 'Network', 'Infrastructure', 'Workforce', 'Collaborators', 'Certification', 'Baseline submitted', 'Baseline downloaded', 'Budget', 'BABA Addendum', 'Report Details', 'Financial Transactions', 'Indirect Expense', 'Remarks & Attachments', 'Addendum A', 'Addendum B', 'Addendum C', 'Annual Report', 'Annual report submitted'}
    if not isinstance(completed, (list, tuple)) or any(not isinstance(step, str) or step not in allowed_steps for step in completed):
        raise ValueError('The report resume state is invalid.')
    scope['completed_sections'] = json.dumps(list(completed))
    scope['allow_submitted'] = 'true' if allow_submitted or (suite_id == 'report.annual.draft' and not annual_draft_only and 'Annual report submitted' in completed) else 'false'
    if suite_id == 'report.upload.attachment' and fields.get('upload_base64'):
        try:
            content = base64.b64decode(fields['upload_base64'], validate=True)
            if not 0 < len(content) <= 256_000:
                raise ValueError
            with zipfile.ZipFile(io.BytesIO(content)) as workbook:
                if 'xl/workbook.xml' not in workbook.namelist() or sum(f.file_size for f in workbook.infolist()) > 5_000_000:
                    raise ValueError
        except (ValueError, TypeError, zipfile.BadZipFile):
            raise ValueError('Choose an .xlsx workbook smaller than 250 KB.') from None
        scope['upload_bytes'] = content
    suite = dict(runner.catalog.require(suite_id))
    suite.pop('manual', None)
    suite.update({'class': 'tests.ReportActionsTest', 'method': 'draftAnnual' if suite_id == 'report.annual.draft' and annual_draft_only else REPORT_METHODS[suite_id],
                  'auth': 'credentials', 'timeout_seconds': 1200, 'proof': 'report-completed.jpg'})
    if suite_id == 'report.annual.draft' and annual_draft_only:
        suite.update(title='Save annual report draft',
                     verifies='The selected annual report draft was filled and saved.',
                     assertion='The selected annual report draft could not be saved.')
    return runner._run(suite, browser_id=browser_id, report_fields=scope)
