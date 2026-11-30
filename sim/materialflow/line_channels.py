"""Physical source/line channels, distinct from the public controller subset."""
SUPPLY_STOCKS=('raw','pump','header','bypass','suction')
LINE_STOCKS=('mix1','mix2','recirculation','circulation','equalizer','waterFeed','stockFeed',
    'toReactor','toBuffer','toReceiver','reactor','buffer','receiver','suction')
LINE_COMMANDS=('water_inlet','stock_inlet','recirculate','to_reactor','to_buffer','to_receiver')
SMOOTH_CHECK_VARIANTS=('LeakLow','LeakHigh','CloseLow','CloseHigh')
# Fixed command schedules: (tick of 0.1 s, payload updates); '{i}' expands to every line index.
SOURCE_LINE_SCHEDULE=((10,{'water_pump':.8,'stock_pump':.8}),(20,{'line{i}_water_inlet':1.}),(100,{'line{i}_stock_inlet':1.}))
COLD_TRANSFER_SCHEDULE=SOURCE_LINE_SCHEDULE+((200,{'line{i}_recirculate':1.}),(220,{'line{i}_to_reactor':1.}),
    (240,{'line{i}_to_buffer':1.}),(260,{'line{i}_to_receiver':1.}))
# Closing and trip gate: close mix->reactor so the reactor drains into the buffer until the reactor-low switch
# cuts reactor->buffer, then the buffer drains into the receiver until the buffer-low switch cuts buffer->receiver.
# Both transfers stay commanded open; the feeds, recirculation and pumps are closed by command.
CLOSE_TRIP_SCHEDULE=COLD_TRANSFER_SCHEDULE+((300,{'line{i}_to_reactor':0.}),(340,{'line{i}_stock_inlet':0.}),
    (380,{'line{i}_water_inlet':0.}),(420,{'line{i}_recirculate':0.}),(660,{'water_pump':0.,'stock_pump':0.}))
# Asymmetric dual-line gate (two lines only): line 1 repeats the close-trip programme; line 2 starts later on the shared
# supplies, runs its own transfers, closes mix->reactor at 45 s to drive both of its low-level trips, then closes its feeds.
DUAL_ASYM_SCHEDULE=((10,{'water_pump':.8,'stock_pump':.8}),(20,{'line1_water_inlet':1.}),(60,{'line2_water_inlet':1.}),
    (100,{'line1_stock_inlet':1.}),(140,{'line2_stock_inlet':1.}),(200,{'line1_recirculate':1.}),(220,{'line1_to_reactor':1.}),
    (240,{'line1_to_buffer':1.,'line2_recirculate':1.}),(260,{'line1_to_receiver':1.}),(280,{'line2_to_reactor':1.}),
    (300,{'line1_to_reactor':0.}),(320,{'line2_to_buffer':1.}),(340,{'line1_stock_inlet':0.,'line2_to_receiver':1.}),
    (380,{'line1_water_inlet':0.}),(420,{'line1_recirculate':0.}),(450,{'line2_to_reactor':0.}),
    (700,{'line2_water_inlet':0.,'line2_stock_inlet':0.}),(740,{'line2_recirculate':0.}),(800,{'water_pump':0.,'stock_pump':0.}))
# B1 open-loop thermal gate on the pre-charged 15 kg reactor: utility pumps 0.8 at 1 s, heater and hot jacket 5-305 s,
# chiller and cold jacket from 310 s. Supply pumps and line commands stay idle.
THERMAL_HEAT_SCHEDULE=((10,{'hot_pump':.8,'cold_pump':.8}),(50,{'hot_source':1.,'line{i}_hot_jacket':1.}),
    (3050,{'hot_source':0.,'line{i}_hot_jacket':0.}),(3100,{'cold_source':1.,'line{i}_cold_jacket':1.}))


def merged(*schedules):
    """One update per tick; updates at the same tick are combined."""
    ticks={}
    for steps in schedules:
        for tick,updates in steps:ticks.setdefault(tick,{}).update(updates)
    return tuple(sorted(ticks.items()))


# Driven-trip re-qualification on SLM-2b (declared 5 November 2026): the A1/A2 programmes unchanged on the filling plant,
# plus the filling plant's own low-level cut-offs. The waste route opens with the mix->reactor close, so the reactor-low
# switch also cuts reactor->waste; both dosing heads open after the buffer-low trip and stay commanded open, so the
# receiver-low switch cuts both. Utilities, jackets and the thermal plant stay idle.
SLT_CLOSE_TRIP_SCHEDULE=merged(CLOSE_TRIP_SCHEDULE,((300,{'line{i}_to_waste':1.}),(620,{'line{i}_fill_a':1.,'line{i}_fill_b':1.})))
SLT_DUAL_TRIP_SCHEDULE=merged(DUAL_ASYM_SCHEDULE,((300,{'line1_to_waste':1.}),(450,{'line2_to_waste':1.}),
    (620,{'line1_fill_a':1.,'line1_fill_b':1.}),(820,{'line2_fill_a':1.,'line2_fill_b':1.})))
# DUAL-CIP-STIFF diagnosis (5 November 2026, diagnostic only, not gates): utility pumps on, supply idle. A opens and closes
# line 1's hot jacket, then opens line 2's while line 1's closed valve decays; B omits line 2; C never opens line 1.
HOTDX_BASE=((10,{'hot_pump':.8,'cold_pump':.8}),(100,{'hot_source':1.}),(3000,{'hot_source':0.}))
HOTDX_A=merged(HOTDX_BASE,((100,{'line1_hot_jacket':1.}),(1000,{'line1_hot_jacket':0.}),(1500,{'line2_hot_jacket':1.})))
HOTDX_B=merged(HOTDX_BASE,((100,{'line1_hot_jacket':1.}),(1000,{'line1_hot_jacket':0.})))
HOTDX_C=merged(HOTDX_BASE,((1500,{'line2_hot_jacket':1.}),))
SCHEDULES={'source-line':(20.,SOURCE_LINE_SCHEDULE),'cold-transfer':(40.,COLD_TRANSFER_SCHEDULE),'close-trip':(80.,CLOSE_TRIP_SCHEDULE),
    'dual-asym':(100.,DUAL_ASYM_SCHEDULE),'thermal-heat':(700.,THERMAL_HEAT_SCHEDULE),
    'slt-close-trip':(130.,SLT_CLOSE_TRIP_SCHEDULE),'slt-dual-trip':(150.,SLT_DUAL_TRIP_SCHEDULE),
    'slt-dual-hotdx-a':(400.,HOTDX_A),'slt-dual-hotdx-b':(400.,HOTDX_B),'slt-dual-hotdx-c':(400.,HOTDX_C)}


def schedule_updates(name,n_lines=1):
    """Horizon in seconds and {tick: payload updates} with line indices expanded."""
    horizon,steps=SCHEDULES[name]
    return horizon,{tick:{k.format(i=i):v for k,v in updates.items() for i in range(1,n_lines+1)} for tick,updates in steps}


def transfer_channels(n_lines=1):
    """Extra physical reads for the cold-transfer and close-trip gates: vessel levels and the recirculation pump flow."""
    return [f'line[{i}].{n}' for i in range(1,n_lines+1) for n in
        ['mix1.level','mix2.level','reactor.level','buffer.level','receiver.level','recirculation.dischargeCheck.m_flow']]


def source_line_spec(n_lines=1,preopen=False,smooth_check=None):
    # PI adoption 2 Nov 2026 (RKA): the single default line uses the smooth-check candidate with Buildings
    # library defaults l=1e-3, dpValve_closing=100 Pa (dpValve_nominal/2, a library convention, not measured).
    # None selects that default; False selects the legacy MSL-check model. PI adoption 2 Nov 2026 (RKA): the
    # dual-line default uses CPSWetSmoothCheckDual after its own 20 s gate; preopen stays MSL.
    if smooth_check is None:smooth_check=not preopen
    if type(n_lines) is not int or n_lines not in (1,2):raise ValueError('One or two physical lines required')
    nodes=tuple(f'{s}.{n}' for s in ['water','stock'] for n in SUPPLY_STOCKS)+tuple(
        f'line[{i}].{n}' for i in range(1,n_lines+1) for n in LINE_STOCKS)
    pumps=('water.pump','stock.pump')+tuple(f'line[{i}].recirculation' for i in range(1,n_lines+1))
    fields=[n+'.'+f for n in nodes for f in ['mass','tracerMass','energy']]
    fields += [n+'.mechanicalExchange' for n in nodes if n not in pumps]+[n+'.work' for n in pumps]
    fields += [s+'.'+f for s in ['water','stock'] for f in ['pressure','pump.actualRPM','pumpCommand']]
    public=[]
    for i in range(1,n_lines+1):
        prefix=f'line[{i}].'
        public += [prefix+n for n in ['measuredMixMass','measuredReactorMass','measuredBufferMass','measuredFraction1','measuredFraction2']]
        fields += [prefix+n+'.'+f for n in ['waterFeed','stockFeed','toReactor','toBuffer','toReceiver']
            for f in ['massFlow','transferredMass','transferredTracer','transferredEnthalpy']]
        fields += [prefix+f'effective[{j}]' for j in range(1,7)]
        fields += [prefix+n for n in ['inletHigh','recirculationLow','reactorHigh','bufferHigh','receiverHigh','temperatureHigh']]
    names=['water_pump','stock_pump']+[f'line{i}_{n}' for i in range(1,n_lines+1) for n in LINE_COMMANDS]
    payload={name:{'node':f'requested[{i}]','minimum':0.,'maximum':1.} for i,name in enumerate(names,1)}
    receipt={'epoch':'consumedEpoch','time':'consumedAt','reject_count':'rejectedCommits',
        **{name:f'applied[{i}]' for i,name in enumerate(names,1)}}
    if preopen and n_lines!=1:raise ValueError('Initial preopen candidate is scoped to one line')
    if smooth_check and preopen:raise ValueError('Smooth-check candidate excludes the preopen wrapper')
    if smooth_check in SMOOTH_CHECK_VARIANTS and n_lines!=1:raise ValueError('Smooth-check sensitivity variants are scoped to one line')
    if smooth_check not in (False,True,*SMOOTH_CHECK_VARIANTS):raise ValueError('Unknown smooth-check variant')
    spec={'model':(f'CPSWetSmoothCheckSensitivity.{smooth_check}.FeedLineInput' if smooth_check in SMOOTH_CHECK_VARIANTS else
        ('CPSWetSmoothCheck.FeedLineInput' if n_lines==1 else 'CPSWetSmoothCheckDual.FeedLineInput') if smooth_check else
        'CPSNativeLine.PreopenFeedLineInput' if preopen else
        ('CPSNativeLine.FeedLineInput' if n_lines==1 else 'CPSNativeLine.DualFeedLineInput')),
        'payload':payload,'epoch':'requestedEpoch','commit':'commitRequest','receipt':receipt,
        'read_channels':['time',*fields,*public,*receipt.values()]}
    return spec,{'nodes':nodes,'pumps':pumps,'public_controller_channels':public}


UTILITY_COMMANDS=('hot_source','hot_pump','cold_source','cold_pump')
UTILITY_FIELDS=('waterMass','storedEnergy','reservoirTemperature','sourceHeat','ambientHeat','pumpWork','mechanicalExchange')


FILL_LANES=('a','b')
FILL_FIELDS=('massFlow','transferredMass','transferredTracer','transferredEnthalpy')


def thermal_line_spec(n_lines=1,cip=False,filling=False,steady_local=False):
    """Native I/O contract of CPSWetThermal.ThermalLineInput (cip: ProductionLineInput with the reactor drain to waste;
    filling: FillingLineInput, which adds the two receiver dosing heads per line on top of cip; steady_local: a steady-state
    local momentum revision of the filling plant, True or 'SL' for SLM-1, 'SL2' for SLM-1b and 'SLC'/'SLD'/'SLS'/'SLT' for the SLM-1c/1d/2/2b
    candidates (CPSWetThermalSLM), same contract under its own model identity)."""
    if filling and not cip:raise ValueError('The filling plant includes the CIP route')
    # 'SLT-HFIX': SLM-2b with the plan H-fix protections (CPSWetHFix, 30 November 2026); same contract, its own model identity.
    if steady_local not in (False,True,'SL','SL2','SLC','SLD','SLS','SLT','SLT-HFIX'):raise ValueError('Unknown steady-local revision')
    # SLM-2b alone also has a declared dual identity (CPSWetThermalSLMDual, 4 November 2026); the other variants stay single-line.
    if steady_local and (not filling or n_lines!=1 and steady_local not in ('SLT','SLT-HFIX')):raise ValueError('SLM-1 is declared for the single filling line only')
    spec,hardware=source_line_spec(n_lines)
    names=list(spec['payload'])+list(UTILITY_COMMANDS)+[f'line{i}_{n}' for i in range(1,n_lines+1) for n in ['hot_jacket','cold_jacket']]
    if cip:names+=[f'line{i}_to_waste' for i in range(1,n_lines+1)]
    if filling:names+=[f'line{i}_fill_{L}' for L in FILL_LANES for i in range(1,n_lines+1)]
    spec['payload']={name:{'node':f'requested[{k}]','minimum':0.,'maximum':1.} for k,name in enumerate(names,1)}
    spec['receipt']={'epoch':'consumedEpoch','time':'consumedAt','reject_count':'rejectedCommits',**{name:f'applied[{k}]' for k,name in enumerate(names,1)}}
    reads=[f'{c}.{f}' for c in ['hot','cold'] for f in UTILITY_FIELDS]
    reads+=[f'{c}.{f}[{i}]' for c in ['hot','cold'] for f in ['branchFlow','heatToLoad','deliveredHeat'] for i in range(1,n_lines+1)]
    reads+=[f'{c}.wall[{i}].T' for c in ['hot','cold'] for i in range(1,n_lines+1)]
    reads+=[f'{n}[{i}]' for n in ['reactorTemperature','measuredReactorTemperature','jacketWetted'] for i in range(1,n_lines+1)]
    reads+=transfer_channels(n_lines)
    spec['model']='CPSWetThermal.ThermalLineInput' if n_lines==1 else 'CPSWetThermal.DualThermalLineInput'
    if cip:
        spec['model']='CPSWetThermal.ProductionLineInput' if n_lines==1 else 'CPSWetThermal.DualProductionLineInput'
        extra=[f'line[{i}].{n}' for i in range(1,n_lines+1) for n in ['waste','toWaste']];hardware['nodes']=tuple(hardware['nodes'])+tuple(extra)
        reads+=[f'{n}.{f}' for n in extra for f in ['mass','tracerMass','energy','mechanicalExchange']]
        reads+=[f'line[{i}].toWaste.{f}' for i in range(1,n_lines+1) for f in ['massFlow','transferredMass','transferredTracer','transferredEnthalpy']]
        reads+=[f'line[{i}].{n}' for i in range(1,n_lines+1) for n in ['waste.level','wasteHigh','effectiveWaste']]
    if filling:
        spec['model']='CPSWetThermal.FillingLineInput' if n_lines==1 else 'CPSWetThermal.DualFillingLineInput'
        if steady_local:spec['model']={True:'CPSWetThermal.FillingLineInputSL','SL':'CPSWetThermal.FillingLineInputSL',
            'SL2':'CPSWetThermal.FillingLineInputSL2','SLC':'CPSWetThermalSLM.FillingLineInputSLC',
            'SLD':'CPSWetThermalSLM.FillingLineInputSLD','SLS':'CPSWetThermalSLM.FillingLineInputSLS',
            'SLT':'CPSWetThermalSLM.FillingLineInputSLT' if n_lines==1 else 'CPSWetThermalSLMDual.DualFillingLineInputSLT',
            'SLT-HFIX':'CPSWetHFix.FillingLineInputSLT' if n_lines==1 else 'CPSWetHFix.DualFillingLineInputSLT'}[steady_local]
        heads=[f'line[{i}].fill{L.upper()}' for i in range(1,n_lines+1) for L in FILL_LANES];hardware['nodes']=tuple(hardware['nodes'])+tuple(heads)
        reads+=[f'{n}.{f}' for n in heads for f in ['mass','tracerMass','energy','mechanicalExchange',*FILL_FIELDS,'drive.position']]
        reads+=[f'line[{i}].{n}' for i in range(1,n_lines+1) for n in ['receiverLow','effectiveFillA','effectiveFillB','productDensity']]
        public=[f'line[{i}].measuredReceiverMass' for i in range(1,n_lines+1)]+[f'{n}.transferredMass' for n in heads]
        reads+=[c for c in public if c not in reads];hardware['public_controller_channels']+=public
    spec['read_channels']=[c for c in spec['read_channels'] if not c.startswith('applied[')]+reads+[v for k,v in spec['receipt'].items() if k not in ('epoch','time','reject_count')]
    hardware['public_controller_channels']+=[f'measuredReactorTemperature[{i}]' for i in range(1,n_lines+1)]
    return spec,hardware
