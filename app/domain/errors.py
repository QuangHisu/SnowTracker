"""Transport-independent failures exposed by application boundaries."""


class ProviderError(Exception):
    """Missing configuration or invalid provider data; message is safe to expose."""


class UpstreamError(Exception):
    """An upstream transport failed; never expose URLs or credentials."""
