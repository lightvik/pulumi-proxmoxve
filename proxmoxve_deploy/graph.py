"""Order in which the resources are created."""

from __future__ import annotations

from collections import defaultdict

from .errors import UserError
from .models import Inventory, Resource

Plan = list[tuple[Resource, list[Resource]]]


def plan(inventory: Inventory) -> Plan:
    """Every resource with the ones it depends on, dependencies first."""
    resources = list(inventory.resources())
    providers: dict[str, list[Resource]] = defaultdict(list)
    for resource in resources:
        for key in resource.provides():
            providers[key].append(resource)

    result: Plan = []
    done: set[int] = set()
    path: list[Resource] = []

    def visit(resource: Resource) -> None:
        if id(resource) in done:
            return
        if any(resource is ancestor for ancestor in path):
            loop = [item.resource_name() for item in path] + [resource.resource_name()]
            raise UserError(f"Ресурсы зависят друг от друга по кругу: {' → '.join(loop)}")
        path.append(resource)
        dependencies: dict[int, Resource] = {}
        for key in resource.requires():
            for dependency in providers.get(key or "", []):
                visit(dependency)
                dependencies[id(dependency)] = dependency
        path.pop()
        done.add(id(resource))
        result.append((resource, list(dependencies.values())))

    for resource in resources:
        visit(resource)
    return result
