"""Order in which the resources are created."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterator

from .errors import UserError
from .models import Inventory, Resource

Plan = list[tuple[Resource, list[Resource]]]


def plan(inventory: Inventory) -> Plan:
    """Every resource with the ones it depends on, dependencies first."""
    resources = list(inventory.resources())
    by_name = {resource.resource_name(): resource for resource in resources}
    providers: dict[str, list[Resource]] = defaultdict(list)
    for resource in resources:
        for key in resource.provides():
            providers[key].append(resource)

    result: Plan = []
    done: set[int] = set()
    path: list[Resource] = []

    def needed(resource: Resource) -> Iterator[Resource]:
        for key in resource.requires():
            yield from providers.get(key or "", [])
        for name in resource.depends_on or []:
            if name not in by_name:
                raise UserError(
                    f"{resource.resource_name()}: depends_on ссылается на {name}, "
                    "но такого ресурса в инвентаре нет"
                )
            yield by_name[name]

    def visit(resource: Resource) -> None:
        if id(resource) in done:
            return
        if any(resource is ancestor for ancestor in path):
            loop = [item.resource_name() for item in path] + [resource.resource_name()]
            raise UserError(f"Ресурсы зависят друг от друга по кругу: {' → '.join(loop)}")
        path.append(resource)
        dependencies: dict[int, Resource] = {}
        for dependency in needed(resource):
            visit(dependency)
            dependencies[id(dependency)] = dependency
        path.pop()
        done.add(id(resource))
        result.append((resource, list(dependencies.values())))

    for resource in resources:
        visit(resource)
    return result
