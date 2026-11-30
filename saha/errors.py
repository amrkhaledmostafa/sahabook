"""errors.py - problems the user can fix; the CLI and web page show them as messages."""


class SahaError(Exception):
    """Base class for every expected problem."""


class NotFoundError(SahaError):
    """A pitch, customer or booking does not exist."""


class InvalidInputError(SahaError):
    """A value breaks a format or business rule."""


class ConflictError(SahaError):
    """The pitch is already booked at that time."""
