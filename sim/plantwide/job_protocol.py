"""Idempotent job-completion request envelope for the trusted robot supervisor."""
import copy


class JobProtocol:
    def __init__(self, execute):
        self.execute=execute
        self.last_sequence=0
        self.cache={}
        self.trace=[]

    def handle(self, request):
        sequence=request.get('sequence') if isinstance(request,dict) else None
        if not isinstance(request,dict) or set(request)!={'sequence','job_id','operation'} or type(sequence) is not int or sequence<1 or not isinstance(request['job_id'],str) or request['operation']!='complete_and_next':
            return {'sequence':sequence,'accepted':False,'reason':'invalid_schema'}
        if sequence in self.cache:
            old,response=self.cache[sequence]
            if old!=request:return {'sequence':sequence,'accepted':False,'reason':'sequence_payload_conflict'}
            self.trace.append({'request':copy.deepcopy(request),'response':copy.deepcopy(response),'replay':True})
            return copy.deepcopy(response)
        if sequence!=self.last_sequence+1:
            return {'sequence':sequence,'accepted':False,'reason':'out_of_order'}
        response={'sequence':sequence,**self.execute(request['job_id'])}
        self.last_sequence=sequence
        self.cache[sequence]=(copy.deepcopy(request),copy.deepcopy(response))
        self.trace.append({'request':copy.deepcopy(request),'response':copy.deepcopy(response),'replay':False})
        return response
