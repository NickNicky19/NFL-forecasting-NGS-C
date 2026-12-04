"""Manual M3-0 reception-mean producer and independent recovery entry point.

The registered single-writer account owns the clocks, spending and publication.
Recovery never opens that account. The live adapter takes an already-open
account and a C-bound cohort; it cannot create either.
"""
import argparse
from dataclasses import dataclass
from contextlib import nullcontext
import gzip
import hashlib
import io
import json
import os
from pathlib import Path
import re
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
PRODUCT = 'C-M3-v1.1::rec::M3-0::base::MEAN_POINT'
CONTROLLER = 'e710dcb2c38ca43292299e664015584a2cb20509'
CLOSED = 'da04664cef34635aa1e8a9385f8707e09ec0667b'
PREVIOUS = 'reports/shared-game-sim-01/saved-method-follow-through-v1/'
REPORT = 'reports/shared-game-sim-01/focused-over-policy-v1/'
PROJECTIONS = 'sources/m3-reception-recovery-v1/'
INDEX = 'reports/abc-championship/EXPORT_INDEX.json'


def git_body(revision, path):
    if not re.fullmatch('[a-f0-9]{40}',revision):
        raise ValueError('An exact Git revision is required')
    return subprocess.check_output(['git','show',revision+':'+path],cwd=ROOT)


def received_body(window, slot):
    from m3_reception_delivery_window import response_body
    record=window.state()['reads'][slot]
    wire=(window.work/(slot+'.http')).read_bytes()
    if record['state']!='RECEIVED' or sha(wire)!=record['SHA256'] or len(wire)!=record['received_bytes']:
        raise ValueError('Missing metered receipt for '+slot)
    return response_body(wire)


def read_reserved(window, slot, endpoint):
    from m3_reception_delivery_io import github_read
    if slot not in window.state()['reads']:
        github_read(window, slot, endpoint)
    return received_body(window, slot)


def website_admission(window, cohort):
    from m3_reception_delivery_io import SITE
    from m3_reception_delivery_manual import consume_registration
    from m3_reception_delivery_window import load
    from urllib.parse import urlencode

    window.check(30, cohort.admitted_by)
    owners = getattr(window, 'owner_routes', None)
    if owners is None:
        owners = load(window.work / 'ATTENDED_HANDOFF.json')
    site = owners['website']
    comment_id = site.get('website_preissue_comment_id')
    if comment_id:
        endpoint = f'repos/{SITE}/issues/comments/{int(comment_id)}'
    else:
        query = urlencode({'since': window.amendment['window_UTC']['open'], 'per_page': 8})
        endpoint = f'repos/{SITE}/issues/1/comments?{query}'
    body = read_reserved(window, 'website_preissue', endpoint)
    write_once(window.work / 'website_preissue-body.json', body)
    comments = json.loads(body)
    comments = comments if isinstance(comments, list) else [comments]
    handed_off = window.work / 'WEBSITE_REGISTRATION_HANDOFF.json'
    supplied = load(handed_off) if handed_off.exists() else None
    matches = []
    for comment in comments:
        if comment.get('author_association') not in ('OWNER', 'MEMBER', 'COLLABORATOR'):
            continue
        locator = comment.get('html_url', '')
        if not re.fullmatch(r'https://github\.com/' + re.escape(SITE) + r'/pull/1#issuecomment-\d+', locator):
            continue
        documents = [supplied] if supplied is not None else []
        if supplied is None:
            text = comment['body'].strip()
            for candidate in [text, *re.findall(r'```(?:json)?\s*(\{.*?\})\s*```', text, re.I | re.S)]:
                try:
                    documents.append(json.loads(candidate))
                except ValueError:
                    continue
        for document in documents:
            if (not isinstance(document, dict) or str(document.get('game')) != str(cohort.event['native_event_id'])
                    or document.get('product') != PRODUCT):
                continue
            review = document.get('owner_verification', {})
            if (not review.get('owner_statement') or review['owner_statement'] not in comment['body']
                    or review.get('locator', locator) != locator):
                continue
            if not {'registry', 'catalog'} <= document.keys():
                continue
            wire_hash = window.state()['reads']['website_preissue']['SHA256']
            if review.get('owner_wire_sha256', wire_hash) != wire_hash:
                raise ValueError('Website handoff wire disagrees with the metered receipt')
            matches.append(dict(document, game=cohort.event['native_event_id'],
                                owner_verification=dict(review, locator=locator, owner_wire_sha256=wire_hash)))
    if len(matches) != 1:
        raise ValueError('One matching website preissue admission is required on the registered route')
    return consume_registration(window, matches[0], cohort=cohort)


def capture_proof(window, cohort):
    from m3_reception_delivery import server_proof
    from m3_reception_delivery_io import BRANCH, REPO
    from urllib.parse import urlencode

    window.check(completion=True, before=cohort.issue_by)
    original = window.state()['publications']['original']
    if original['state'] != 'ACCEPTED':
        raise ValueError('The original forecast publication must be acknowledged')
    commit = original['commit']
    query = urlencode({'event': 'pull_request', 'branch': BRANCH,
                       'created': '>=' + original['started_UTC'][:10], 'per_page': 6})
    finder = 'find_capture_run'
    first_find = finder not in window.state()['reads']
    body = read_reserved(window, finder, f'repos/{REPO}/actions/workflows/c-checks-pages.yml/runs?{query}')
    runs = [run for run in json.loads(body)['workflow_runs'] if run['head_sha'] == commit
            or any(p['number'] == 65 and p['head']['sha'] == commit for p in run.get('pull_requests', []))]
    if len(runs) != 1:
        raise ValueError('No unique normal capture check under the reserved lookup')
    run = runs[0]
    if run['status'] != 'completed' and not first_find:
        endpoint = f"repos/{REPO}/actions/runs/{int(run['id'])}"
        for slot in ('capture_completed', 'same_run_terminal'):
            earlier = slot in window.state()['reads']
            run = json.loads(read_reserved(window, slot, endpoint))
            if run['status'] == 'completed' or not earlier:
                break
    if run['status'] != 'completed':
        return {'status': 'WAITING_FOR_CAPTURE_CHECK', 'workflow_run_id': run['id']}
    return server_proof(window, run, commit, received_body(window, 'original'), cohort=cohort)


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def write_once(path, raw):
    """An interrupted write never replaces a previously accepted body."""
    import tempfile
    path.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent,delete=False) as temp:
        name=temp.name
        try:
            temp.write(raw)
            temp.flush()
            os.fsync(temp.fileno())
        except BaseException:
            os.unlink(name)
            raise
    try:
        try:
            os.link(name,path)
        except FileExistsError:
            if path.read_bytes()!=raw:
                raise ValueError('Immutable recovery destination conflict')
        directory=os.open(path.parent,os.O_RDONLY)
        try:
            os.fsync(directory)
        finally:
            os.close(directory)
    finally:
        os.unlink(name)


def accounting_checkpoint(window, phase, previous=None):
    """Persist only the replay-safe counters and commitments. Publish via C's normal route."""
    if phase!='fit-claim':
        raise ValueError('Unknown checkpoint phase')
    state=window.state()
    run=state['run']
    if not re.fullmatch(r'C-[A-Za-z0-9-]+',run) or state['product']!=PRODUCT:
        raise ValueError('Unknown ledger identity')
    if previous is not None and not re.fullmatch(r'[a-f0-9]{64}',previous):
        raise ValueError('Invalid parent checkpoint')
    # Read keys and status/counter fields only. Exclude response bodies, private
    # paths, queries, headers, source URLs and process/network identifiers.
    reads={k:{c:v[c] for c in ('state','limit','received_bytes') if c in v}
           for k,v in state['reads'].items()}
    sources={k:{c:v[c] for c in ('state','sha256','bytes','observed_UTC') if c in v}
             for k,v in state['source'].items()}
    record=dict(run=run,product=PRODUCT,phase=phase,state=state['state'],approval=state['approval'],
                previous_sha256=previous,fit_attempts=len(state['fit_attempts']),
                CPU_s=str(window.charged_cpu(state)),active_elapsed_s=str(window.active_elapsed(state)),
                prior_totals=state['prior'],prior_logical=state['prior_source_logical'],prior_wire=state['prior_source_wire'],
                new_source_wire=sum(len(v.get('wire',[])) for v in state['source'].values()),
                new_source_wire_bytes=sum(w.get('bytes',0) for v in state['source'].values() for w in v.get('wire',[])),
                debited_source_slots=sources,debited_read_slots=reads,publication_slots=sorted(state['publications']),
                private_account_sha256=sha(window.path.read_bytes()),
                recovery_rule='A spent or uncertain fit is never repeated. Resume only from a verified durable output.')
    raw=(json.dumps(record,sort_keys=True,separators=(',',':'),allow_nan=False)+'\n').encode()
    path=ROOT/'prospective/receipts'/run/'account'/'fit-claim.json'
    write_once(path,raw)
    if path.read_bytes()!=raw:
        raise ValueError('Checkpoint readback mismatch')
    return dict(path=path.relative_to(ROOT).as_posix(),sha256=sha(raw),bytes=len(raw))


def restore(revision, destination):
    """Materialize the real training design and closed accounting from immutable objects."""
    import numpy as np
    from m3_reception_recovery import weekly_design, verified

    dest=Path(destination).resolve()
    if not dest.is_relative_to((ROOT/'private').resolve()):
        raise ValueError('Restore protected work only inside the C private working area')
    if not dest.exists():
        dest.mkdir(parents=True,mode=0o700)
    if dest.stat().st_mode & 0o077:
        raise ValueError('Recovery directory must be private')
    successor_path = 'reports/abc-championship/weekly-forecast-20261201/PRODUCER_RECOVERY.json'
    successor = subprocess.check_output(['git','ls-tree','--name-only',revision,'--',successor_path],cwd=ROOT).strip()
    manifest=json.loads(git_body(revision,successor_path if successor else REPORT+'RECOVERY_MANIFEST.json'))
    receipt={'revision':revision,'controller':CONTROLLER,'closure':CLOSED,'reopened':[]}
    members=[(b,dest) for b in manifest['restore_files']]
    members.extend((b,dest/'current-producer') for b in manifest.get('producer_implementation',[]))
    for binding,folder in members:
        name=binding['path']
        path=(folder/name).resolve()
        if not path.is_relative_to(dest) or not re.fullmatch(r'[\w./+-]+',name):
            raise ValueError('Invalid recovery member')
        raw=git_body(binding.get('revision',revision),name)
        if len(raw)!=binding['bytes'] or sha(raw)!=binding['sha256']:
            raise ValueError('Immutable recovery member changed')
        write_once(path,raw)
        verified(path,binding)
        receipt['reopened'].append({'path':str(path.relative_to(dest)),'sha256':sha(raw),'bytes':len(raw)})
    # The feature/label arithmetic actually invoked must match the bound source files.
    for name in ('src/data_v2.py','src/contracts_v2.py','src/targeted_data_m3.py','src/forward_sources_v4.py','src/m3_reception_recovery.py'):
        if (ROOT/name).read_bytes()!=(dest/name).read_bytes():
            raise ValueError('Recovery executable disagrees with immutable source')
    terminal=json.loads((dest/(PREVIOUS+'DEN_PIT_TERMINAL_V1.json')).read_bytes())
    successor=json.loads((dest/(REPORT+'PRODUCER_CHECKPOINT.json')).read_bytes())
    if terminal['status']!='CLOSED_UNOPENED' or successor['active_run'] is not None or successor['remaining_spend_authority']!=0:
        raise ValueError('Terminal restoration cannot open an account')
    projection=json.loads((dest/(PROJECTIONS+'MANIFEST.json')).read_bytes())
    bodies=[verified(dest/PROJECTIONS/b['file'],b) for b in projection['projections']]
    raw=weekly_design(dest,bodies[0],gzip.decompress(bodies[1]),receipt,projected=True)
    if not receipt['byte_exact']:
        raise ValueError('Reconstructed container is not the original design')
    design=dest/'design.npz'
    write_once(design,raw)
    with np.load(io.BytesIO(design.read_bytes()),allow_pickle=False) as matrix:
        if set(matrix.files)!={'X','y','roles'} or list(matrix['X'].shape)!=[22369,32] or matrix['y'].shape!=matrix['roles'].shape or matrix['y'].shape!=(22369,):
            raise ValueError('Reopened design schema mismatch')
    example=json.loads(gzip.decompress((dest/manifest['historical_model']).read_bytes()))
    if example['schema']!='C-NUMERIC-LEAF-v4' or example['kind']!='count' or len(example['imputation'])!=32:
        raise ValueError('Historical preprocessing or model schema mismatch')
    receipt.update(historical_example='2026 W9 only',historical_trees=len(example['trees']),
                   imputation_features=len(example['imputation']),current_fit_attempts=0,new_forecasts=0,
                   original_parked_ledger='UNRECOVERED',successor_state=successor['state'])
    return receipt


@dataclass(frozen=True)
class Cohort:
    run: str
    event: dict
    draft_by: str
    admitted_by: str
    native_by: str
    issue_by: str
    envelope_by: str
    expiry: str
    publication_base: str = CONTROLLER

    @property
    def folder(self):
        return ROOT/'prospective/runs'/self.run

    @property
    def server(self):
        return ROOT/'prospective/receipts'/(self.run+'-server.json')


def active_registration():
    head=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip()
    return json.loads(git_body(head,INDEX)).get('focused_over_policy_v1',{}).get('active_producer_registration')


def supervisor_lock(window,stage):
    """The numerical child must inherit a pipe from the process holding the actual writer lock."""
    import fcntl
    import stat
    fd=int(os.environ.pop('M3_STAGE_PIPE','-1'))
    if fd<0 or not stat.S_ISFIFO(os.fstat(fd).st_mode):
        raise ValueError('Registered stage supervisor required')
    with os.fdopen(fd,'rb') as pipe:
        if pipe.read(96)!=f'{os.getppid()}:{stage}'.encode():
            raise ValueError('Wrong numerical supervisor')
    with window.lock_path.open('rb') as lock:
        try:
            fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError:
            return nullcontext()
        raise ValueError('Supervisor does not hold the registered writer lock')


def produce(window, stage, *, registration, **evidence):
    """One manual entry for an authorized metered controller. Acquire its writer lock.

    The index must name an immutable C registration. The caller supplies the
    real account and the existing owner's phase-specific receipt bytes.
    """
    from m3_reception_delivery_window import instant, utc
    import m3_reception_delivery as delivery

    active=active_registration()
    if not active or active!=registration:
        raise ValueError('No matching active producer registration')
    raw=git_body(active['revision'],active['path'])
    if sha(raw)!=active['sha256']:
        raise ValueError('Producer registration changed')
    authorized=json.loads(raw)
    if 'publication_base' not in authorized['cohort']:
        raise ValueError('Active cohort must pin its reviewed publication base')
    cohort=Cohort(**authorized['cohort'])
    event=cohort.event
    if authorized['product']!=PRODUCT or not re.fullmatch(r'C-[A-Za-z0-9-]+',cohort.run):
        raise ValueError('Incorrect run or product')
    times=[instant(t) for t in (cohort.draft_by,cohort.admitted_by,cohort.native_by,cohort.issue_by,cohort.envelope_by,cohort.expiry,event['kickoff_UTC'])]
    if times!=sorted(times) or utc()>=instant(cohort.expiry):
        raise ValueError('Invalid producer window')
    guard=supervisor_lock(window,stage) if stage in ('draft','issue') else window.locked()
    with guard:
        state=window.state()
        if (state['state']!='OPEN' or state['run']!=cohort.run or state['approval']!=authorized['account_approval']
                or state['product']!=PRODUCT or cohort.run=='C-M3-REC-MEAN-20261127-DEN-PIT-01'):
            raise ValueError('Active registered account required')
        mandate=window.amendment['window_UTC']
        expected=(mandate['season'],mandate['week'],mandate['game'],str(mandate['native_event']),
                  mandate['away'],mandate['home'],instant(mandate['kickoff']))
        actual=(event['season'],event['week'],event['game_id'],str(event['native_event_id']),
                event['away_team'],event['home_team'],instant(event['kickoff_UTC']))
        if actual!=expected or instant(cohort.expiry)!=instant(mandate['latest_current_use_exclusive']) or instant(cohort.issue_by)!=instant(mandate['issue_and_server_persistence_before']):
            raise ValueError('Cohort differs from authorized account')
        window.check(completion=stage in ('proof','packet','publish-envelope'))
        if stage=='draft':
            from m3_reception_delivery_io import commit_files, push_once, read_c_file, source_body
            def persist_claim():
                binding=accounting_checkpoint(window,'fit-claim')
                path=ROOT/binding['path']
                commit=commit_files([path],'Reserve the single registered reception mean fit')
                push_once(window,'fit_claim',cohort=cohort)
                if sha(read_c_file(window,'fit_claim',path,commit))!=binding['sha256']:
                    raise ValueError('No durable fit claim readback')
            claim=ROOT/'prospective/receipts'/cohort.run/'account'/'fit-claim.json'
            if claim.exists() or window.state()['fit_attempts']:
                raise ValueError('Fit claimed; recover existing output or preserve the interruption')
            delivery.check_storage(window,evidence['previous_work'],cohort.folder)
            for key in ('schedule','roster','weekly'):
                if key not in window.state()['source']:
                    source_body(window,key,cohort=cohort)
            return delivery.draft(window,evidence['previous_work'],cohort=cohort,persist_fit_claim=persist_claim)
        if stage=='admit':
            return website_admission(window,cohort)
        if stage=='issue':
            if (cohort.folder/'FORECASTS.json.xz').exists():
                raise ValueError('Originals already persisted; resume publication or recovery')
            if 'native' not in window.state()['source']:
                from m3_reception_delivery_io import source_body
                source_body(window,'native',cohort=cohort)
            return delivery.issue(window,cohort=cohort)
        if stage=='proof':
            return capture_proof(window,cohort)
        if stage=='packet':
            return delivery.envelope(window,cohort=cohort)
        if stage in ('publish-draft','publish-original','publish-envelope'):
            from m3_reception_delivery_manual import publish_and_reopen
            return publish_and_reopen(window,stage.removeprefix('publish-'),cohort=cohort)
        raise ValueError('Unknown producer stage')


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action',choices=['restore','status','open','run','worker'])
    parser.add_argument('--revision',required=True)
    parser.add_argument('--destination',type=Path)
    parser.add_argument('--stage',choices=['draft','admit','issue','proof','packet','publish-draft','publish-original','publish-envelope'])
    parser.add_argument('--work',type=Path)
    args=parser.parse_args()
    if args.action=='restore':
        if args.destination is None:
            parser.error('restore needs a private --destination')
        result=restore(args.revision,args.destination)
    elif args.action=='status':
        result=json.loads(git_body(args.revision,REPORT+'PRODUCER_CHECKPOINT.json'))
    else:
        from m3_reception_account import RegisteredRun
        from m3_reception_delivery_manual import monitor_stage
        active=active_registration()
        if not active or active['revision']!=args.revision:
            raise SystemExit('No active producer account at this revision')
        if not args.work or (args.action!='open' and not args.stage):
            parser.error('run needs the private --work and registered --stage')
        raw=git_body(active['revision'],active['path'])
        if sha(raw)!=active['sha256']:
            raise ValueError('Active registration hash mismatch')
        binding=json.loads(raw)
        if args.action=='open':
            from m3_reception_account import open_registered
            open_registered(args.work,binding)
            print(json.dumps(dict(state="OPEN",run=binding["cohort"]["run"],fit_attempts=0)))
            return
        window=RegisteredRun(args.work,binding)
        if args.action=='worker' and args.stage not in ('draft','issue'):
            raise ValueError('Unregistered numerical child stage')
        if args.stage in ('draft','issue') and args.action=='run':
            with window.locked():
                command=[sys.executable,str(Path(__file__).resolve()),'worker','--revision',args.revision,
                         '--work',str(window.work),'--stage',args.stage]
                cutoff=window.cohort['draft_by' if args.stage=='draft' else 'native_by']
                monitor_stage(window,args.stage,None,command=command,cutoff=cutoff,rss_limit=window.limits['RSS_bytes'])
            result={'run':window.cohort['run'],'stage':args.stage,'exit':'completed'}
        else:
            evidence={}
            if args.stage=='draft':
                evidence['previous_work']=window.work/'verified-weekly-design'
            output=produce(window,args.stage,registration=active,**evidence)
            result={'run':window.cohort['run'],'stage':args.stage,'exit':'completed'}
            if isinstance(output,dict) and output.get('status')=='WAITING_FOR_CAPTURE_CHECK':
                result.update(exit='pending', **output)
    print(json.dumps(result,sort_keys=True))


if __name__=='__main__':
    main()
