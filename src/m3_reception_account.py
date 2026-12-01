"""Attach the manual producer to an already opened, registered C account."""
from decimal import Decimal
from pathlib import Path
import resource

from m3_reception_delivery_window import Window, instant, load, require, sha, stamp, utc, exclusive, canonical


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
