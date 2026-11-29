"""Compatibility entry point for backend.storage.trust_profiles."""
if __package__:
    from ._compat import redirect
else:
    from _compat import redirect


redirect(__name__, 'backend.storage.trust_profiles', 'main')
