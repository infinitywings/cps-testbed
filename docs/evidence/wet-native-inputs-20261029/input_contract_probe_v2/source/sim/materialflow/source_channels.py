"""Declared physical channels for the source fixture; no simulator dependency."""
NODES=tuple('source.'+n for n in ['raw','pump','header','bypass','suction'])+('feed[1]','feed[2]','receiver[1]','receiver[2]')
FIELDS=tuple(n+'.'+f for n in NODES for f in ['mass','tracerMass','energy'])
FIELDS+=tuple(n+'.mechanicalExchange' for n in NODES if n!='source.pump')
FIELDS+=('source.pump.work','source.pressure','source.pump.pressure','source.pump.actualRPM','source.pumpCommand','source.bypass.massFlow')
FIELDS+=tuple(f'feed[{i}].{f}' for i in [1,2] for f in ['command','massFlow','transferredMass','transferredTracer','transferredEnthalpy'])
