"""Compatibility entry point for research.experiments.run_experiments."""
if __package__:
    from ._compat import redirect
else:
    from _compat import redirect


redirect(__name__, 'research.experiments.run_experiments', 'main')
