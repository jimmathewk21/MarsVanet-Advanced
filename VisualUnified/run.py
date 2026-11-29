"""Compatibility entry point for backend.api.server."""
if __package__:
    from ._compat import redirect
else:
    from _compat import redirect


redirect(__name__, 'backend.api.server', 'main')
