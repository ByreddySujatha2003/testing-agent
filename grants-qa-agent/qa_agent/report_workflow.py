"""Run Reports on one selected existing project, retaining completed reports on retry."""
import json
from .report_runs import generated_report_fields

WORKFLOW_ID='report.flow.full'
ANNUAL_SECTIONS=['Addendum A','Addendum B','Addendum C','Certification','Annual Report']

def run_workflow(runner,client,project,fields,browser_id,resume=None,options=None):
    resume=resume or {'completed':[],'sections':{}}
    completed=list(resume.get('completed',[]))
    sections=dict(resume.get('sections',{}))
    runs=[]
    labels=[]
    failure=None
    progress=getattr(runner,'progress_context',None)

    def step(key,label,start,execute):
        nonlocal failure
        labels.append(label)
        if key in completed:
            return True
        if progress:progress.emit(start)
        run_id=execute(sections.get(key,[]))
        runs.append(run_id)
        result=runner.get_run_result(run_id)
        if result['outcome']!='passed':
            sections[key]=result.get('report_data',{}).get('completed_steps',[])
            failure=result
            return False
        sections.pop(key,None)
        completed.append(key)
        if progress:progress.emit(label,'milestone',key)
        return True

    def outcome():
        return {'runs':runs,'failure':failure,'labels':labels,
                'resume':{'completed':completed,'sections':sections}}

    if not step('baseline','Baseline report completed and downloaded.',
                'Working on the baseline report for '+project+'…',
                lambda saved:runner.run_report('report.baseline.create',client,project,fields,None,browser_id,saved,allow_submitted=True)):
        return outcome()
    if options is None or not options.get('baseline_submitted') or any(not options.get(k) for k in ('technical','financial','annual')):
        available=runner.report_options(client,project,browser_id)
        if available['outcome']!='passed' or 'report_data' not in available:
            failure=available
            if available.get('run_id'):runs.append(available['run_id'])
            return outcome()
        options=available['report_data']
    for required in ('technical','financial','annual'):
        if not options.get(required):
            failure={'outcome':'blocked','detail':'Grants shows no '+required+' reporting periods for this project. Review its reporting schedule before continuing.'}
            return outcome()
    for kind in ['technical','financial']:
        for period in options.get(kind,[]):
            key=period['type']+'|'+period['year']+'|'+period['period']
            label='Semiannual '+kind+' report for '+period['period']+' completed and downloaded.'
            if not step(key,label,'Working on the semiannual '+kind+' report for '+period['period']+'…',
                        lambda saved,p=period:runner.run_report('report.semiannual.create',client,project,fields,p,browser_id,saved,allow_submitted=True)):
                return outcome()
    for period in options.get('annual',[]):
        key='Annual|'+period['year']+'|'+period['period']
        draft_key=key+'|draft'
        if not period.get('submitted') and draft_key not in completed:
            if progress:progress.emit('Filling the annual report for '+period['period']+'…')
            run_id=runner.run_report('report.annual.draft',client,project,fields,period,browser_id,sections.get(draft_key,[]),allow_submitted=True,annual_draft_only=True)
            runs.append(run_id)
            result=runner.get_run_result(run_id)
            if result['outcome']!='passed':
                sections[draft_key]=result.get('report_data',{}).get('completed_steps',[])
                failure=result
                return outcome()
            completed.append(draft_key)
            sections.pop(draft_key,None)
            if progress:progress.emit('Annual report for '+period['period']+' saved. Submitting it now…')
        def submit_annual(saved,p=period):
            suite=dict(runner.catalog.require('report.annual.draft'))
            suite.update(id='report.annual.submit.selected',title='Complete annual report',method='completeAnnual',
                         verifies='The selected annual report was submitted and its download was verified.',
                         assertion='The annual report or its download could not be completed.',timeout_seconds=1200)
            scope=dict(fields,client=client,project=project,type='Annual',year=p['year'],period=p['period'],
                       completed_sections=json.dumps(ANNUAL_SECTIONS),allow_submitted='true')
            return runner._run(suite,browser_id=browser_id,report_fields=scope)
        if not step(key,'Annual report for '+period['period']+' completed, submitted, and downloaded.',
                    'Completing the annual report for '+period['period']+'…',submit_annual):
            return outcome()
    return outcome()
