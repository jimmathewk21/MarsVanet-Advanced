"""Compatibility entry point for backend.security.m3_adaptive_trust.reputation."""
if __package__:
    from ._compat import redirect
else:
    from _compat import redirect


redirect(__name__, 'backend.security.m3_adaptive_trust.reputation')
