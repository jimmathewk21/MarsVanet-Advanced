"""Compatibility entry point for research.experiments.smoke_phase1."""
if __package__:
    from ._compat import redirect
else:
    from _compat import redirect


redirect(__name__, 'research.experiments.smoke_phase1', 'main')
