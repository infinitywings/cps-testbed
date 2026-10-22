"""Bind cached-curve reference sources/families; callers also audit raw CSV."""
def verify_curve_binding(build,reference,readback):
    all_curves=build['model'].startswith('CPSFactoryAllCurveCache.')
    if not all_curves and not build['model'].startswith('CPSFactoryCurveCache.'):
        raise ValueError('Unknown cached-curve model')
    required={'CPSFactorySupplyStorage.mo','CPSFactoryCurveCache.mo'}
    if all_curves:required.add('CPSFactoryAllCurveCache.mo')
    if (not required<=set(build['extra_source_sha256'])
            or reference['extra_source_sha256']!=build['extra_source_sha256']
            or reference['source_sha256']!=build['source_sha256']):
        raise ValueError('Curve reference does not bind all factory sources')
    if all_curves:
        if (reference['model']!='CPSFactoryAllCurveCache.CurveEquivalence'
                or set(readback.get('curves',{}))!={'utility','product'}
                or build.get('compiler_options')!='' or reference.get('compiler_options')!=''):
            raise ValueError('Both curve families and original compiler settings required')
        return 'all-curves-v1'
    return 'single-curve-v1'
