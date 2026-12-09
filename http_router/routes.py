from __future__ import annotations

from types import MappingProxyType
from typing import TYPE_CHECKING, Any, Callable, Mapping, Pattern
from urllib.parse import unquote

from .router import Router
from .utils import identity, parse_path, prepare_route_params

if TYPE_CHECKING:
    from .types import THosts, TMethods, TPath, TStr


class RouteMatch:
    """Holds the result of a route match.

    Attributes:
        path: Whether the path matched (True/False)
        method: Whether the HTTP method is allowed (True/False)
        target: The callable bound to this route (or ``None``)
        params: URL parameters captured by the pattern, or ``None`` for static routes

    A ``RouteMatch`` is truthy only when both path and method match.
    """

    __slots__ = "method", "params", "path", "target"

    def __init__(
        self,
        path: bool,
        method: bool,
        target=None,
        params: Mapping[str, Any] | None = None,
    ):
        self.path = path
        self.method = method
        self.target = target
        self.params = params

    def __setattr__(self, name: str, value: Any) -> None:
        if hasattr(self, name):
            raise AttributeError(f"{type(self).__name__} is read-only: {name}")  # noqa: TRY003
        object.__setattr__(self, name, value)

    def __delattr__(self, name: str) -> None:
        raise AttributeError(f"{type(self).__name__} is read-only: {name}")  # noqa: TRY003

    def __bool__(self):
        return self.path and self.method

    def __repr__(self):
        return f"<RouteMatch path:{self.path} method:{self.method} - {self.target}>"


NO_MATCH = RouteMatch(False, False)


def _is_float(value: str) -> bool:
    left, dot, right = value.partition(".")
    return left.isdecimal() and (not dot or right.isdecimal())


def _simple_param(
    path: str,
    params: dict[str, Callable],
) -> tuple[str, str, Callable, str] | None:
    """Describe a one-parameter template that does not need the regex."""
    start = path.find("{")
    if start < 0 or path.count("{") != 1 or path.count("}") != 1:
        return None
    end = path.find("}", start + 1)
    if end < 0:
        return None
    name = path[start + 1 : end]
    converter = params.get(name)
    if converter not in (str, int, float):
        return None
    prefix = path[:start]
    suffix = path[end + 1 :]
    if prefix and not prefix.endswith("/"):
        return None
    if suffix and not suffix.startswith("/"):
        return None
    return prefix, name, converter, suffix


class Route:
    """Base class for static (non-parameterized) routes.

    Matches an exact path string against the request path and HTTP method.
    """

    __slots__ = "has_hosts", "has_methods", "hosts", "methods", "path", "target"

    def __init__(
        self, path: str, methods: TMethods | None = None, target: Any = None,
        *, hosts: THosts | None = None,
    ):
        """Create a static route.

        :param path: Exact URL path (e.g. ``"/users"``)
        :param methods: Allowed HTTP method(s). ``None`` means any method.
        :param hosts: Allowed host(s), compared verbatim. ``None`` means any host.
        :param target: Callable to invoke on match (or ``None``)
        """
        methods, hosts = prepare_route_params(methods, hosts)
        self.has_methods = bool(methods)
        self.has_hosts = bool(hosts)
        self.path = path
        self.methods = methods
        self.hosts = hosts
        self.target = target

    def __lt__(self, route: Route) -> bool:
        """Sort routes by path (for __routes__ ordering)."""
        assert isinstance(route, Route), "Only routes are supported"
        return self.path < route.path

    def match(self, path: TStr, method: TStr, host: TStr | None = None) -> RouteMatch:
        """Check if this route matches the given path, method and host.

        :param path: Request URL path
        :param method: HTTP method string (e.g. ``"GET"``)
        :param host: Request host, compared verbatim, or ``None``. A route with
            ``hosts`` doesn't match a host it doesn't list, as if its path hadn't matched.

        Returns a ``RouteMatch`` with the appropriate flags set.
        """
        return RouteMatch(
            path == self.path and (not self.has_hosts or host in (self.hosts or ())),
            not self.has_methods or (method in (self.methods or ())),
            self.target,
        )


class DynamicRoute(Route):
    """A route with path parameters (e.g. ``/users/{id}``).

    Uses a compiled regex pattern to extract URL segments and bind them
    as keyword arguments on ``RouteMatch.params``.
    """

    __slots__ = "matcher", "params", "pattern", "simple", "unquote"

    def __init__(  # noqa: PLR0913
        self, path: TPath, methods: TMethods | None = None, target: Any = None,
        pattern: Pattern | None = None, params: dict | None = None,
        *,
        hosts: THosts | None = None,
        unquote: bool = True,
    ):
        """Create a dynamic route.

        :param path: URL pattern string (e.g. ``"/users/{id}"``)
        :param methods: Allowed HTTP method(s). ``None`` means any method.
        :param hosts: Allowed host(s), compared verbatim. ``None`` means any host.
        :param target: Callable to invoke on match (or ``None``)
        :param pattern: Pre-compiled regex. If ``None``, parsed from ``path``.
        :param params: Parameter converters dict (e.g. ``{"id": int}``)
        :param unquote: Unquote captured values after matching (default ``True``).

        Raises AssertionError if no pattern can be extracted when ``pattern=None``.
        """
        if pattern is None:
            path, pattern, params = parse_path(path)
            if pattern is None:
                raise ValueError(f"Invalid dynamic path: {path!r}")  # noqa: TRY003
        self.pattern = pattern
        self.matcher = pattern.match
        self.params = params or {}
        self.simple = _simple_param(path, self.params) if isinstance(path, str) else None
        self.unquote = unquote
        super(DynamicRoute, self).__init__(
            path,  # type: ignore[arg-type]
            methods=methods, hosts=hosts, target=target,
        )

    def _match_simple(  # noqa: PLR0911
        self, path: str,
    ) -> dict[str, Any] | None:
        """Match a one-parameter template without regex and groupdict."""
        simple = self.simple
        if simple is None:
            return None
        prefix, name, converter, suffix = simple
        if prefix and not path.startswith(prefix):
            return None
        if suffix and not path.endswith(suffix):
            return None
        end = len(path) - len(suffix) if suffix else len(path)
        value = path[len(prefix) : end]
        if not value or "/" in value:
            return None
        if converter is str:
            return {name: unquote(value) if self.unquote and "%" in value else value}
        if converter is int:
            if not value.isdecimal():
                return None
            return {name: int(value)}
        if not _is_float(value):
            return None
        return {name: float(value)}

    def match(self, path: TStr, method: TStr, host: TStr | None = None) -> RouteMatch:
        """Check if this route matches using its regex pattern.

        Extracts captured URL segments into ``params`` on success.
        """
        if self.has_hosts and host not in (self.hosts or ()):
            return NO_MATCH

        method_matches = not self.has_methods or (method in (self.methods or ()))
        if self.simple is not None and not path.endswith("\n"):
            params = self._match_simple(path)
            if params is None:
                return NO_MATCH
            return RouteMatch(True, method_matches, self.target, MappingProxyType(params))

        match = self.matcher(path)
        if match is None:
            return NO_MATCH

        return RouteMatch(
            True,
            method_matches,
            self.target,
            MappingProxyType(
                {
                    key: None
                    if value is None
                    else self.params.get(key, identity)(
                        value if not self.unquote or "%" not in value else unquote(value),
                    )
                    for key, value in match.groupdict().items()
                },
            ),
        )


class PrefixedRoute(Route):
    """Matches any path that starts with a given prefix.

    Used internally for nested routers (Mount).
    """

    __slots__ = ()

    def __init__(self, path: TStr, methods: TMethods | None = None, target: Any = None,
        *, hosts: THosts | None = None,
    ):
        """Create a prefix-based route.

        :param path: Prefix to match (e.g. ``"/api"``)
        :param methods: Allowed HTTP method(s). ``None`` means any method.
        :param hosts: Allowed host(s), compared verbatim. ``None`` means any host.
        :param target: Callable to invoke on match (usually a sub-router)
        """
        path, pattern, _ = parse_path(path)
        if pattern:
            raise ValueError("Prefix doesn't support patterns.")  # noqa: TRY003

        super(PrefixedRoute, self).__init__(
            path.rstrip("/"), methods=methods, hosts=hosts, target=target,
        )

    def match(self, path: TStr, method: TStr, host: TStr | None = None) -> RouteMatch:
        """Check if the request path starts with this prefix."""
        prefix_matches = not self.path or path == self.path or path.startswith(self.path + "/")
        return RouteMatch(
            prefix_matches and (not self.has_hosts or host in (self.hosts or ())),
            not self.has_methods or (method in (self.methods or ())),
            self.target,
        )


class Mount(PrefixedRoute):
    """Mount a nested Router under a URL prefix.

    Combines prefix matching with delegation to the mounted router
    for sub-path resolution.
    """

    __slots__ = ()

    def __init__(self, path: TStr, methods: TMethods | None = None, router: Router | None = None,
        *, hosts: THosts | None = None,
    ):
        """Create a mount point for a nested router.

        :param path: Mount prefix (e.g. ``"/api"``)
        :param methods: Allowed HTTP method(s). ``None`` means any method.
        :param hosts: Allowed host(s), compared verbatim. ``None`` means any host.
        :param router: The nested Router instance to delegate to. Defaults to a new empty Router.
        """
        router = router or Router()
        super(Mount, self).__init__(path, methods=methods, hosts=hosts, target=router.match)

    def match(self, path: TStr, method: TStr, host: TStr | None = None) -> RouteMatch:
        """Check prefix and delegate remaining path to the mounted router."""
        match: RouteMatch = super(Mount, self).match(path, method, host)
        if match.path and match.method:
            target: Callable = self.target
            return target(path[len(self.path):] or "/", method, host)

        return match


# ruff: noqa: FBT001, FBT003
