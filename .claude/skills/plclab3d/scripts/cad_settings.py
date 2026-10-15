"""Read / edit a PLC-Lab project's CadObjectsSettings.json (skill bindings).

PLC-Lab stores only skills whose settings differ from the defaults, keyed by the
exact Blender object name (tagName == classData.ObjectName). Renaming an object in
Blender orphans its entry, so rename it here too.

Usage:
    python cad_settings.py <project_dir> show
    python cad_settings.py <project_dir> rename "<old object name>" "<new object name>"
    python cad_settings.py <project_dir> set "<object name>" <ClassProperties> <Prop>=<json value> [...]
        e.g. set "Belt {Conveyor}{-X}{Collider} M1" ConveyerBeltProperties 'MoveForward="M1"' Axis=3
    python cad_settings.py <project_dir> adopt <other.json> "<name there>" "<name here>"
        copy an object's entries from another settings file (a PLC-Lab backup in
        Backup-CadObjectSettings/, or another project) under a new object name

Set requires an existing entry for that object/class (configure it once in the
Skill Manager, or adopt one). PLC-Lab rewrites this file from memory on
"Reload Model" and on exit, and drops entries whose object no longer exists, so
edit it only while PLC-Lab is CLOSED. A timestamped backup is written to
Backup-CadObjectSettings/ first.
"""
import json
import os
import shutil
import sys
import time

FILE = "CadObjectsSettings.json"


def load(project):
    path = os.path.join(project, FILE)
    if not os.path.exists(path):
        return path, []
    with open(path, encoding="utf-8-sig") as f:
        return path, json.load(f)


def save(path, data):
    if os.path.exists(path):
        backup_dir = os.path.join(os.path.dirname(path), "Backup-CadObjectSettings")
        os.makedirs(backup_dir, exist_ok=True)
        shutil.copy2(path, os.path.join(backup_dir, f"CadObjectsSettings_{time.strftime('%Y-%m-%d_%H-%M-%S')}_claude.json"))
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, separators=(",", ":"))


def main(argv):
    if len(argv) < 2:
        raise SystemExit(__doc__)
    project, cmd, args = argv[0], argv[1], argv[2:]
    path, data = load(project)

    if cmd == "show":
        for e in data:
            cd = {k: v for k, v in e["classData"].items()
                  if k not in ("Id", "ObjectName") and not isinstance(v, dict)}
            print(f"{e['tagName']}  [{e['classPropertiesName']}]  {json.dumps(cd, ensure_ascii=False)}")
        return

    if cmd == "rename":
        old, new = args
        hits = [e for e in data if e["tagName"] == old]
        for e in hits:
            e["tagName"] = new
            e["classData"]["ObjectName"] = new
        save(path, data)
        print(f"renamed {len(hits)} entr{'y' if len(hits) == 1 else 'ies'}")
        return

    if cmd == "set":
        name, cls, *pairs = args
        hits = [e for e in data if e["tagName"] == name and e["classPropertiesName"].endswith(cls)]
        if not hits:
            raise SystemExit(f"no entry for '{name}' / {cls}; configure it once in the Skill Manager first")
        for pair in pairs:
            key, raw = pair.split("=", 1)
            try:
                value = json.loads(raw)
            except json.JSONDecodeError:
                value = raw
            for e in hits:
                if key not in e["classData"]:
                    raise SystemExit(f"{cls} has no property '{key}'")
                e["classData"][key] = value
        save(path, data)
        print(f"updated {len(hits)} entr{'y' if len(hits) == 1 else 'ies'}")
        return

    if cmd == "adopt":
        src_file, src_name, new_name = args
        with open(src_file, encoding="utf-8-sig") as f:
            src = [e for e in json.load(f) if e["tagName"] == src_name]
        if not src:
            raise SystemExit(f"'{src_name}' not found in {src_file}")
        data = [e for e in data if e["tagName"] != new_name]
        next_id = max((e["classData"].get("Id", 0) for e in data), default=0) + 1
        for e in src:
            e["tagName"] = new_name
            e["classData"]["ObjectName"] = new_name
            e["classData"]["Id"] = next_id
            next_id += 1
            data.append(e)
        save(path, data)
        print(f"adopted {len(src)} entr{'y' if len(src) == 1 else 'ies'} as '{new_name}'")
        return

    raise SystemExit(f"unknown command {cmd}")


if __name__ == "__main__":
    main(sys.argv[1:])
