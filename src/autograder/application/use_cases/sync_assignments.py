# SPDX-License-Identifier: AGPL-3.0-or-later
"""Bringing the service's assignments in line with the ones the classroom platform declares.

* Gradable assignments that the service does not have are added (watching off).
* Assignments whose template or branch changed are updated; their hidden tests, watch settings
  and Release/score options are kept.
* Assignments the service has but the platform no longer has (or that are no longer gradable)
  are reported as `missing`, and removed only with `remove_missing`: removing an assignment also
  removes its hidden tests.
"""
from __future__ import annotations

import logging
from dataclasses import dataclass, field

from ..errors import AssignmentNotGradable, ClassroomNotFound, ExternalServiceError
from ..ports import AssignmentStore, ClassroomPlatform
from .check_assignment import CheckAssignment

log = logging.getLogger(__name__)


@dataclass
class SyncItem:
    classroom: str
    assignment: str
    action: str          # added, updated, unchanged, skipped, missing, removed
    reason: str = ""
    template: str | None = None
    warnings: list[str] = field(default_factory=list)


class SyncAssignments:
    def __init__(self, platform: ClassroomPlatform, assignments: AssignmentStore,
                 check: CheckAssignment) -> None:
        self.platform = platform
        self.assignments = assignments
        self.check = check

    def execute(self, classroom: str | None = None, remove_missing: bool = False,
                dry_run: bool = False) -> list[SyncItem]:
        store = self.assignments
        classrooms = [classroom] if classroom else self.platform.list_classrooms()
        items: list[SyncItem] = []
        for room in classrooms:
            try:
                declared_list = self.platform.declared_assignments(room)
            except (ClassroomNotFound, ExternalServiceError) as exc:
                raise ClassroomNotFound(f"classroom {room} not found in {self.platform.name}: "
                                        f"{exc.message}", classroom=room) from None
            current = {a.slug: a for a in store.list_all() if a.classroom == room}
            gradable = set()
            for declared in declared_list:
                slug = declared.slug
                if not slug:
                    continue
                item = SyncItem(classroom=room, assignment=slug, action="skipped")
                items.append(item)
                if declared.template is None:
                    item.reason = "it has no template"
                    continue
                template, ref = declared.template.repo, declared.template.branch
                item.template = template
                if not declared.individual:
                    item.reason = "group assignments are not graded yet"
                    continue
                if declared.uses_platform_autograder:
                    item.reason = ("it uses the Classroom 50 autograder (\"Do not use the "
                                   "built-in autograder\" is off)")
                    continue
                existing = current.get(slug)
                try:
                    item.warnings = self.check.execute(
                        room, slug, template, ref,
                        existing.hidden_tests if existing else None, declared=declared)
                except AssignmentNotGradable as exc:
                    item.reason = str(exc)
                    continue
                gradable.add(slug)
                if existing is None:
                    item.action = "added"
                    if not dry_run:
                        store.upsert(room, slug, template, ref, True, True)
                elif (existing.template, existing.ref) != (template, ref):
                    item.action = "updated"
                    item.reason = f"template was {existing.template}@{existing.ref}"
                    if not dry_run:
                        store.upsert(room, slug, template, ref, existing.publish_release,
                                     existing.save_score)
                else:
                    item.action = "unchanged"
            for slug, existing in current.items():
                if slug in gradable:
                    continue
                skipped = next((i for i in items if i.classroom == room and i.assignment == slug),
                               None)
                missing = SyncItem(classroom=room, assignment=slug, template=existing.template,
                                   action="missing",
                                   reason=(f"no longer gradable: {skipped.reason}" if skipped
                                           else "not in Classroom 50 any more"))
                if remove_missing:
                    missing.action = "removed"
                    if not dry_run:
                        store.delete(room, slug)
                # A missing assignment that is still declared already has a "skipped" item.
                items = [i for i in items
                         if not (i.classroom == room and i.assignment == slug)] + [missing]
        if not dry_run:
            log.info("sync with %s: %s", self.platform.name,
                     ", ".join(f"{i.classroom}/{i.assignment} {i.action}" for i in items
                               if i.action not in ("unchanged", "skipped")) or "no changes")
        return items
