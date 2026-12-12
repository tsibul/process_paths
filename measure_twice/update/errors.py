"""The error of every step of the update."""


class UpdateError(Exception):
    """A step of the update that cannot go on; the installed program stays as
    it was.

    :ivar code: what went wrong: ``format``, ``signature``, ``unknown_key``,
        ``url`` (release description); ``network``, ``http``, ``size``,
        ``sha256``, ``cancelled`` (download); ``archive``, ``content``,
        ``swap`` (install).
    """

    def __init__(self, code: str, message: str = "") -> None:
        super().__init__(message or code)
        self.code = code
