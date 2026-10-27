"""Avoid the experimental RigidPrim flat-list per-sensor binding ambiguity."""


def shared_filter_paths(sensor_paths,filter_paths,reference_candidates=('/World/Floor','/World/Handling/Q502Deck')):
    sensors=list(sensor_paths);filters=list(filter_paths)
    if not sensors or not filters or len(set(filters))!=len(filters):raise ValueError('Explicit unique contact sensors/filters required')
    if len(sensors)==len(filters):
        reference=next((path for path in reference_candidates if path not in filters),None)
        if reference is None:raise ValueError('Distinct actual reference filter required for shared contact binding')
        filters.append(reference)
    return filters
