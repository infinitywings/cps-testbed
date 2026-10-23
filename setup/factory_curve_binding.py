"""Bind cached-curve reference sources/families; callers also audit raw CSV."""
def verify_curve_binding(build,reference,readback):
    scalar=build['model'].startswith('CPSFactoryScalarCurveCache.')
    all_curves=scalar or build['model'].startswith('CPSFactoryAllCurveCache.')
    if not all_curves and not build['model'].startswith('CPSFactoryCurveCache.'):
        raise ValueError('Unknown cached-curve model')
    required={'CPSFactorySupplyStorage.mo','CPSFactoryCurveCache.mo'}
    if all_curves:required.add('CPSFactoryAllCurveCache.mo')
    if scalar:required.add('CPSFactoryScalarCurveCache.mo')
    if (not required<=set(build['extra_source_sha256'])
            or reference['extra_source_sha256']!=build['extra_source_sha256']
            or reference['source_sha256']!=build['source_sha256']):
        raise ValueError('Curve reference does not bind all factory sources')
    if all_curves:
        expected_model=('CPSFactoryScalarCurveCache' if scalar else 'CPSFactoryAllCurveCache')+'.CurveEquivalence'
        if (reference['model']!=expected_model
                or set(readback.get('curves',{}))!={'utility','product'}
                or build.get('compiler_options')!='' or reference.get('compiler_options')!=''):
            raise ValueError('Both curve families and original compiler settings required')
        if scalar:
            if readback.get('representation_checks')!={'utility_scalar_vector_exact':True,'product_scalar_vector_exact':True}:
                raise ValueError('Exact scalar/vector reference checks required')
            return 'scalar-curves-v1'
        return 'all-curves-v1'
    return 'single-curve-v1'


def audit_bound_curve_reference(root,contract):
    if contract=='all-curves-v1':
        from setup.audit_factory_all_curve_reference import audit
    elif contract=='scalar-curves-v1':
        from setup.audit_factory_scalar_curve_reference import audit
    else:raise ValueError('Unknown multi-curve reference contract')
    return audit(root)
