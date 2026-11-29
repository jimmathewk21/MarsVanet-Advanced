"""Compatibility entry point for backend.security.m1_static.rules."""
if __package__:
    from ._compat import redirect
else:
    from _compat import redirect


redirect(__name__, 'backend.security.m1_static.rules')
