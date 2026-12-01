"""Attach the manual producer to an already opened, registered C account."""
from decimal import Decimal
import json
from pathlib import Path
import resource

from m3_reception_delivery_window import Window, instant, load, require, sha, stamp, utc, exclusive, canonical


def open_registered(work, binding):
    """Start a separately approved successor from the C owner's metered preparation record."""
    from m3_reception_delivery_window import ROOT, cpu_counter
    from m3_weekly_handoff import routes
    from m3_reception_producer import git_body, PRODUCT
    spec=binding["opening"]
    cohort=binding["cohort"]
    run=cohort["run"]
    folder=Path(work).resolve()
    require(folder==(ROOT/"private"/run).resolve() and folder.parent==(ROOT/"private").resolve() and
            folder.is_dir() and not folder.stat().st_mode & 0o077,"Expected private registered run directory")
    require(binding["product"]==PRODUCT and binding["account_approval"] and
            spec["decision"]=="AUTHORIZED_SUCCESSOR" and run not in
            {"C-M3-REC-MEAN-20261127-DEN-PIT-01","C-M3-REC-MEAN-20261126-PHI-DAL-01"},
            "A distinct authorized successor is required")
    # The active immutable C registration must incorporate the actual accounting/admission owner's
    # resolution. Neither the terminal projection nor new source bytes recreate the lost ledger.
    previous=spec["predecessor"]
    body=git_body(previous["revision"],previous["path"])
    old=json.loads(body)
    require(sha(body)==previous["sha256"] and old["state"]=="CLOSED_UNOPENED" and
            old["final_C_CPU_seconds_carry"]=="61.585681" and old["remaining_spend_authority"]==0 and
            spec["ledger_resolution"]=="NEW_ACCOUNT_ORIGINAL_LEDGER_REMAINS_MISSING",
            "Prior event disposition must be accounted for")
    owner=spec["resolution_binding"]
    decision_body=git_body(owner["revision"],owner["path"])
    require(sha(decision_body)==owner["sha256"],"Missing immutable owner's resolution")
    decision=json.loads(decision_body)
    require(decision["ledger_resolution"]==spec["ledger_resolution"] and
            decision["predecessor_sha256"]==previous["sha256"] and decision["account"]==binding["account_approval"] and
            decision["run"]==run and decision["closed_budget_transfer"] is False,
            "Resolution does not cover this account or closed ledger")
    prep_file=folder/"PREPARATION_ACCOUNT.json"
    prep=load(prep_file)
    require(sha(prep_file.read_bytes())==spec["preparation_sha256"] and
            prep["run"]==run and prep["account"]==binding["account_approval"] and
            not prep["fit_claims"] and not prep["uncertain_fit_claims"],"Unbound preparation or existing fit claim")
    wall=binding["amendment"]["window_UTC"]
    now=utc()
    require(instant(wall["open"])<=now<instant(cohort["draft_by"]) and
            instant(cohort["issue_by"])<instant(wall["close"]), "Outside the approved successor window")
    boot=Path("/proc/sys/kernel/random/boot_id").read_text().strip()
    meter=prep["cpu_meter_baseline_usec"]
    require(boot==prep["meter_boot_id"] and isinstance(meter,int) and 0<=meter<=cpu_counter(),
            "Unreconciled preparation meter")
    prior=prep["prior"]
    require(len(prior)==6 and all(Decimal(str(v)).is_finite() and Decimal(str(v))>=0 for v in prior)
            and Decimal(str(prep["precounter_CPU_provision_s"]))>=0,"Invalid prior charges")
    state=dict(approval=binding["account_approval"],run=run,product=PRODUCT,state="OPEN",opened_UTC=stamp(),
               terminal_UTC=None,prior=prior,prior_source_logical=prep["source_logical"],prior_source_wire=prep["source_wire"],
               source={},reads={},publications={},fit_attempts=[],cpu_segments=[],active_meter_start=meter,
               meter_boot_id=boot,startup_provision=prep["precounter_CPU_provision_s"],
               prep_start=prep["opened_UTC"],local_preparation_operations=prep["operations"],
               owner_route_sha256=sha(canonical(binding["handoff"])),predecessor_sha256=previous["sha256"],
               preparation_sha256=spec["preparation_sha256"])
    require(type(prep["source_logical"]) is int and type(prep["source_wire"]) is int and
            0<=prep["source_logical"]<=prep["source_wire"] and instant(prep["opened_UTC"])<=now,
            "Invalid preparation source or clock carry")
    routes(folder,binding,state)
    # C's reviewed translation is bound to the actual Website owner's reopened
    # receipt. Source/catalog approval of the current model still follows the fit.
    website = binding["handoff"]["owners"]["website"]
    consent = decision.get("website_predecessor_acceptance", {})
    require(consent.get("disposition") == "ACCEPT_DISTINCT_SUCCESSOR" and
            consent.get("predecessor_sha256") == previous["sha256"] and
            consent.get("product") == binding["product"] and run in consent.get("runs", []) and
            consent.get("owner_url") == website["immutable_owner_source"] and
            consent.get("owner_sha256") == website["wire_sha256"],
            "Website acceptance of this missing-ledger successor has not been bound")
    cpu=Decimal(str(prior[0]))+Decimal(str(state["startup_provision"]))+Decimal(cpu_counter()-meter)/1000000
    clock=Decimal(str(prior[1]))+Decimal(str((now-instant(wall["open"])).total_seconds()))
    limits=binding["worker"]
    cost=spec["remaining_projection"]
    require(cost["CPU_s"]>0 and cost["wall_s"]>0 and
            cpu+Decimal(str(cost["CPU_s"]+limits["completion_CPU_s"]))<=Decimal(str(limits["CPU_s"])) and
            clock+Decimal(str(cost["wall_s"]+limits["completion_wall_s"]))<=Decimal(str(limits["active_wall_s"])) and
            (instant(wall["close"])-now).total_seconds()>=cost["wall_s"]+limits["completion_wall_s"],
            "Complete remaining path does not fit")
    claim=ROOT/"prospective/receipts"/run/"account"/"fit-claim.json"
    require(not claim.exists() and not (ROOT/"prospective/runs"/run).exists() and
            not (folder/"FIT_ATTEMPT.json").exists(),"Original run or irrevocable fit claim exists")
    exclusive(folder/"ACCOUNT.json",canonical(state)+b"\n")



class RegisteredRun(Window):
    """Existing single writer and counters, with calendar and slots from this run's approval.

    Opening the account, authenticating attendance and acquiring sources remain
    operations of C's registered current-query owner. This adapter never opens
    a closed account, initializes counts or grants a read.
    """
    def __init__(self, work, binding):
        self.work=Path(work).resolve()
        from m3_reception_delivery_window import ROOT
        require(self.work.is_relative_to((ROOT/'private').resolve()) and self.work.is_dir() and
                not self.work.stat().st_mode & 0o077,'Private C account directory required')
        self.lock_path=self.work/'M3_RECEPTION_WRITER.lock'
        self.path=self.work/'ACCOUNT.json'
        self.amendment=binding['amendment']
        self.limits=binding['worker']
        self.cohort=binding['cohort']
        state=self.state()
        if (state['state']!='OPEN' or state['approval']!=binding['account_approval'] or
                state['run']!=self.cohort['run'] or state['product']!=binding['product'] or
                state['terminal_UTC'] is not None or state['active_meter_start'] is None):
            raise ValueError('Matching open single-writer account unavailable')
        if binding.get('handoff', {}).get('mode') == 'PUBLISHED_OWNER_ROUTES_V1':
            from m3_weekly_handoff import routes
            self.owner_routes = routes(self.work, binding, state)
        else:
            attendance=load(self.work/'ATTENDED_HANDOFF.json')
            require(set(attendance)=={'B','website'} and sha(canonical(attendance))==state['attendance_sha256'],
                    'Attended owner handoff required')
            for owner in attendance.values():
                path=(self.work/owner['wire_file']).resolve()
                require(path.is_relative_to(self.work) and sha(path.read_bytes())==owner['wire_sha256'],
                        'Attended owner bytes changed')
            self.owner_routes = attendance
        require(state['meter_boot_id']==Path('/proc/sys/kernel/random/boot_id').read_text().strip(),
                'Different meter epoch; preserve claims and reconcile')
        self.check(completion=True)

    def active_elapsed(self,state=None):
        state=state if state is not None else self.state()
        end=instant(state['terminal_UTC']) if state['terminal_UTC'] else utc()
        start=instant(self.amendment['window_UTC']['open'])
        return Decimal(str(state['prior'][1]))+Decimal(str(max(0.,(end-start).total_seconds())))

    def check(self,remaining_work_cpu=0,before=None,wall_need=0,completion=False):
        state=self.state()
        clock=self.amendment['window_UTC']
        now=utc()
        require(state['state']=='OPEN' and state['active_meter_start'] is not None and instant(clock['open'])<=now<instant(clock['close']),
                'Outside the registered open window')
        reserve=0 if completion else self.limits['completion_CPU_s']
        require(self.charged_cpu(state)+Decimal(str(remaining_work_cpu))+Decimal(str(reserve))<=Decimal(str(self.limits['CPU_s'])),
                'Cumulative CPU or completion reserve')
        wall_reserve=0 if completion else self.limits['completion_wall_s']
        require(self.active_elapsed(state)+Decimal(str(wall_need))+Decimal(str(wall_reserve)) <= Decimal(str(self.limits['active_wall_s'])),
                'Cumulative wall or completion reserve')
        require((instant(before or clock['close'])-now).total_seconds()>wall_need and
                (instant(clock['close'])-now).total_seconds()>wall_need+wall_reserve, 'Remaining calendar gate')
        require(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss*1024<=self.limits['RSS_bytes'],'RSS cap')

    def claim_fit(self):
        self.check(150,self.cohort['draft_by'],180)
        state=self.state()
        require(self.limits['fit_attempts']==1 and not state['fit_attempts'],'Single fit already debited')
        record={'entered_UTC':stamp(),'run':state['run'],'state':'ENTERED'}
        exclusive(self.work/'FIT_ATTEMPT.json',canonical(record)+b'\n')
        state['fit_attempts'].append(record)
        self.put(state)

    def claim_read(self,slot):
        state=self.state()
        reserved=self.limits['read_slots']
        require(slot in reserved and slot not in state['reads'],'Unreserved or spent read')
        self.check(completion=slot in ('server','envelope','pointer','b_result','website_disposition'))
        used=sum(v.get('received_bytes',v['limit']) for v in state['reads'].values())
        cap=min(reserved[slot],self.limits['readback_bytes']-used)
        require(cap>0,'Readback byte cap exhausted')
        state['reads'][slot]=dict(started_UTC=stamp(),limit=cap,state='ENTERED')
        self.put(state)
        return cap

    def claim_publication(self,stage):
        state=self.state()
        slots=self.limits['publication_slots']
        require(stage in slots and stage not in state['publications'],'Unreserved or spent publication')
        self.check(before=slots[stage],completion=stage in ('envelope','closure'))
        state['publications'][stage]=dict(started_UTC=stamp(),state='ENTERED')
        self.put(state)
