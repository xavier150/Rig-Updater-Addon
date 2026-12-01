# SPDX-FileCopyrightText: 2026-2026 Xavier Loux (BleuRaven)
#
# SPDX-License-Identifier: MIT

from typing import List, Union, cast

from .. import bbpl
from .. import rua_json_utils
from . import rua_rig_type

ACTION_SEARCHES = (
    "all_actions", "used_actions", "matching_slot_actions",
    "matching_fcurve_actions", "matching_slot_or_fcurve_actions",
)


def parse_action_searchs(value: object, location: str) -> List[str]:
    items = rua_json_utils.require_list(value, location)
    if not items:
        raise ValueError(f"{location}: expected a non-empty list.")
    searches: List[str] = []
    for index, item in enumerate(items):
        if not isinstance(item, str) or item not in ACTION_SEARCHES:
            raise ValueError(f"{location}[{index}]: expected one of {', '.join(ACTION_SEARCHES)}.")
        if item in searches:
            raise ValueError(f"{location}[{index}]: duplicate action search '{item}'.")
        searches.append(item)
    if "all_actions" in searches and len(searches) != 1:
        raise ValueError(f"{location}: 'all_actions' cannot be combined with other options.")
    if "matching_slot_or_fcurve_actions" in searches and (
        "matching_slot_actions" in searches or "matching_fcurve_actions" in searches
    ):
        raise ValueError(
            f"{location}: 'matching_slot_or_fcurve_actions' cannot be combined with "
            "'matching_slot_actions' or 'matching_fcurve_actions'."
        )
    return searches


def _parse_array_index(value: object, location: str) -> int:
    if type(value) is not int or value < 0:
        raise ValueError(f"{location}: expected a non-negative integer.")
    return value


def _parse_rig_operation(
    item: object, location: str, allow_array_indices: bool,
) -> rua_rig_type.RigControllerReplaceOperation:
    required_keys = {"old", "new", "conflit_resolution"}
    optional_keys = {"old_array_index", "new_array_index"} if allow_array_indices else set()
    keys = set(item.keys()) if isinstance(item, dict) else required_keys
    operation = rua_json_utils.require_dict(
        item, location, required_keys | (keys & optional_keys),
    )
    old_names = rua_json_utils.parse_old_names(operation["old"], f"{location}.old")
    new_name = rua_json_utils.parse_new_name(operation["new"], f"{location}.new")
    resolution = operation["conflit_resolution"]
    options = bbpl.backward_compatibility.rig_action_updater.CONFLIT_RESOLUTIONS
    if not isinstance(resolution, str) or resolution not in options:
        raise ValueError(f"{location}.conflit_resolution: expected one of {', '.join(options)}.")
    if ("old_array_index" in operation) != ("new_array_index" in operation):
        raise ValueError(f"{location}: old_array_index and new_array_index must be specified together.")
    old_array_index = None
    new_array_index = None
    if "old_array_index" in operation:
        old_array_index = _parse_array_index(
            operation["old_array_index"], f"{location}.old_array_index",
        )
        new_array_index = _parse_array_index(
            operation["new_array_index"], f"{location}.new_array_index",
        )
    return rua_rig_type.RigControllerReplaceOperation(
        old_names, new_name, resolution, old_array_index, new_array_index,
    )


def load_rig_controllers_backward_compatibility(filepath: str) -> rua_rig_type.RigControllersBackwardCompatibility:
    document = rua_json_utils.require_dict(rua_json_utils.load_document(filepath), "JSON", {"update_tasks"})
    tasks: List[rua_rig_type.RigControllerUpdateTask] = []
    for index, item in enumerate(rua_json_utils.require_list(document["update_tasks"], "update_tasks")):
        location = f"update_tasks[{index}]"
        optional_keys = {
            "replace_channel_operations", "remove_channel_operations",
            "replace_bone_operations", "remove_bone_operations",
            "remove_starting_channel_operations", "remove_deform_bones",
        }
        keys = {"description", "action_searchs"}
        if isinstance(item, dict):
            if "action_searchs" not in item:
                raise ValueError(
                    f"{location}.action_searchs: required; expected a non-empty list."
                )
            keys.update(key for key in optional_keys if key in item)
        task = rua_json_utils.require_dict(cast(object, item), location, keys)
        description = task["description"]
        if not isinstance(description, str):
            raise ValueError(f"{location}.description: expected a string.")
        searches = parse_action_searchs(task["action_searchs"], f"{location}.action_searchs")
        sections: List[Union[
            rua_rig_type.ReplaceSection, rua_rig_type.RemoveSection,
            rua_rig_type.RemoveStartingChannelSection, rua_rig_type.RemoveDeformBonesSection,
        ]] = []
        for key, value in task.items():
            if key in ("replace_channel_operations", "replace_bone_operations"):
                target = "channel" if key == "replace_channel_operations" else "bone"
                sections.append(rua_rig_type.ReplaceSection(
                    target, rua_json_utils.parse_replacements(
                        value, f"{location}.{key}",
                        lambda operation, operation_location: _parse_rig_operation(
                            operation, operation_location, target == "channel",
                        ),
                    ),
                ))
            elif key in ("remove_channel_operations", "remove_bone_operations"):
                target = "channel" if key == "remove_channel_operations" else "bone"
                sections.append(rua_rig_type.RemoveSection(
                    target, rua_json_utils.parse_removals(value, f"{location}.{key}", rua_rig_type.RemovalOperation),
                ))
            elif key == "remove_starting_channel_operations":
                sections.append(rua_rig_type.RemoveStartingChannelSection(
                    rua_json_utils.parse_starting_prefixes(value, f"{location}.{key}"),
                ))
            elif key == "remove_deform_bones":
                if not isinstance(value, bool):
                    raise ValueError(f"{location}.remove_deform_bones: expected a boolean.")
                if value:
                    sections.append(rua_rig_type.RemoveDeformBonesSection())
        tasks.append(rua_rig_type.RigControllerUpdateTask(description, sections, searches))
    return rua_rig_type.RigControllersBackwardCompatibility(tasks)
