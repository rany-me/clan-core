import getpass
import logging

from sept_lib.errors import SeptError

log = logging.getLogger(__name__)


def get_user_or_default(user: str | None) -> str:
    """Get the user name, defaulting to the logged-in OS username if not provided."""
    if user is None:
        try:
            user = getpass.getuser()
        except Exception as e:
            msg = "No user provided and could not determine logged-in OS username. Please provide an explicit username via argument"
            raise SeptError(msg) from e
    return user


# TODO: Unify with "create sept" should be done automatically
