"""Candidate private DeepSELF read boundary; no transport or activation."""

from collections.abc import Callable, Mapping
from typing import Any

PERSONAL = "chatgpt:johnny-personal"


class DeepSelfReader:
    """Bind trusted configuration, not model-selected identity or project scope."""

    def __init__(
        self,
        *,
        project_ids: frozenset[int],
        call: Callable[[str, Mapping[str, Any]], Mapping[str, Any]],
        enabled: bool = False,
    ) -> None:
        if not project_ids or any(type(i) is not int or i <= 0 for i in project_ids):
            raise ValueError("explicit positive project IDs required")
        self._projects = frozenset(project_ids)
        self._call = call
        self._enabled = enabled

    def list_tasks(self, *, trusted_identity: str) -> dict[str, Any]:
        if not self._enabled or trusted_identity != PERSONAL:
            raise PermissionError("DeepSELF access denied")
        result = self._call(
            "tasks_list",
            {
                "filter": "done = false && project_id in "
                + ",".join(str(i) for i in sorted(self._projects)),
                "fields": ["id", "title", "project_id", "priority", "due_date"],
                "per_page": 20,
            },
        )
        items = result.get("items")
        if not isinstance(items, list):
            raise RuntimeError("invalid upstream result")
        output = []
        for item in items:
            if (
                not isinstance(item, dict)
                or type(item.get("project_id")) is not int
                or item["project_id"] not in self._projects
            ):
                raise PermissionError("upstream project scope mismatch")
            output.append(
                {
                    k: item[k]
                    for k in ("id", "title", "project_id", "priority", "due_date")
                    if k in item
                }
            )
        return {"items": output, "total": result.get("total", len(output))}
