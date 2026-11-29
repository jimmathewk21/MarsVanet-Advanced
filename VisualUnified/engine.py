"""Compatibility entry point for backend.core.engine."""
if __package__:
    from ._compat import redirect
else:
    from _compat import redirect


redirect(__name__, 'backend.core.engine')
