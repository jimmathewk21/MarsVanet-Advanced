"""Compatibility entry point for research.experiments.validate_experiments."""
if __package__:
    from ._compat import redirect
else:
    from _compat import redirect


redirect(__name__, 'research.experiments.validate_experiments', 'main')
