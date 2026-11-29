"""Compatibility entry point for backend.mobility.lanes."""
if __package__:
    from ._compat import redirect
else:
    from _compat import redirect


redirect(__name__, 'backend.mobility.lanes')
