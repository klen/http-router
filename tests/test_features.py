"""Router configuration and lifecycle tests."""
from __future__ import annotations

import copy
import inspect
import pickle

import pytest

from http_router import Router


def test_validator_rejects_invalid_target():
    router = Router(validator=inspect.iscoroutinefunction)

    with pytest.raises(router.RouterError):
        router.route("/", "/simple")(lambda: "simple")


def test_converter_transforms_target():
    router = Router(converter=lambda v: lambda r: (r, v))

    router.route("/")("simple")
    match = router("/")

    assert match.target("test") == ("test", "simple")


def test_route_without_paths_rejects_plain_target(router: Router):
    with pytest.raises(router.RouterError, match="At least one path"):
        router.route()(lambda: "simple")


@pytest.mark.parametrize(
    "clone",
    [copy.copy, copy.deepcopy, lambda router: pickle.loads(pickle.dumps(router))],
    ids=["copy", "deepcopy", "pickle"],
)
def test_router_can_be_cloned(router: Router, clone):
    router.route("/x")("hello")

    assert clone(router)("/x").target == "hello"


@pytest.mark.parametrize(
    "clone",
    [copy.copy, copy.deepcopy, lambda router: pickle.loads(pickle.dumps(router))],
    ids=["copy", "deepcopy", "pickle"],
)
def test_router_with_dynamic_index_can_be_cloned(router: Router, clone):
    for i in range(4):
        router.route(f"/r{i}/{{id}}")(f"r{i}")

    cloned = clone(router)

    assert cloned("/r3/42").target == "r3"


# ruff: noqa: S301
