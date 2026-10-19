"""Check immutable modeled-prefix identity and numerical handoff boundaries."""


def unchanged_modeled_prefix(completed, saved_prefix, boundary_s, tolerance_s=1e-9):
    # Identity/content equality is the primary check. Tolerance only addresses
    # multiplication-versus-addition rounding of the same process-clock instant.
    modeled=[job for job in completed if job['backend']=='event-service']
    return modeled==saved_prefix and all(job['completed_at']<=boundary_s+tolerance_s for job in modeled)
