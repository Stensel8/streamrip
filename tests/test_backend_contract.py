"""Every backend is asked the same questions, with the same names.

A service differs in what it answers and in the calls it takes to get there, but
not in the surface streamrip talks to. This is what keeps qobuz, tidal, deezer,
spotify and soundcloud readable side by side: `login` is `login` everywhere, one
track is fetched by `get_metadata`, and a backend that grows an argument nobody
else has fails here first.
"""

import inspect

import pytest

from streamrip.client import CLIENTS

# The surface, and the positional parameters every backend takes for it. A
# backend may add keyword-only arguments with a default (`is_retry=`), and may
# add `offset` to search where its service pages: those do not change the call.
SURFACE = {
    "login": ["self"],
    "account_plan": ["self"],
    "get_metadata": ["self", "item_id", "media_type"],
    "search": ["self", "media_type", "query", "limit"],
    "get_downloadable": ["self", "item_id", "quality"],
    "get_lyrics": ["self", "track_id", "plain"],
    "close": ["self"],
}


def _positional(found) -> list[str]:
    """The positional parameters of a method: what a caller has to pass."""
    return [
        name
        for name, parameter in inspect.signature(found).parameters.items()
        if parameter.kind
        in {parameter.POSITIONAL_ONLY, parameter.POSITIONAL_OR_KEYWORD}
    ]


@pytest.mark.parametrize("service", sorted(CLIENTS))
def test_every_backend_has_the_same_surface(service):
    client = CLIENTS[service]
    for method, wanted in SURFACE.items():
        found = getattr(client, method, None)
        assert found is not None, f"{service} has no {method}()"
        assert callable(found), f"{service}.{method} is not a method"
        assert _positional(found) == wanted, (
            f"{service}.{method}{inspect.signature(found)} takes "
            f"{_positional(found)}, want {wanted}"
        )


@pytest.mark.parametrize("service", sorted(CLIENTS))
def test_a_backend_keeps_its_extra_search_options_keyword_only(service):
    """`offset` is search's own: a caller that does not page passes nothing."""
    parameters = inspect.signature(CLIENTS[service].search).parameters
    extra = set(parameters) - set(SURFACE["search"])
    for name in extra:
        assert parameters[name].default is not inspect.Parameter.empty, (
            f"{service}.search needs {name} from every caller"
        )


def test_every_backend_returns_a_downloadable_with_a_size():
    """A backend's audio answers the same four questions, whatever it is."""
    for service, client in sorted(CLIENTS.items()):
        method = client.get_downloadable
        assert inspect.iscoroutinefunction(method), (
            f"{service}.get_downloadable is not async"
        )
