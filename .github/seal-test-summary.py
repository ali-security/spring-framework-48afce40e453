"""Summarize the test results of every Gradle test task.

Counts come from Gradle's JUnit XML reports; skip reasons come from the JUnit
Platform open-test-reporting event files, since Gradle's XML drops them.
"""
import collections
import glob
import xml.etree.ElementTree as ET


def local(tag):
    return tag.rsplit("}", 1)[-1]


totals = collections.Counter()
per_module = collections.defaultdict(collections.Counter)
for path in sorted(glob.glob("**/build/test-results/*/TEST-*.xml", recursive=True)):
    module = path.split("/build/test-results/")[0]
    for case in ET.parse(path).getroot().iter("testcase"):
        if case.find("failure") is not None or case.find("error") is not None:
            outcome = "failed"
        elif case.find("skipped") is not None:
            outcome = "skipped"
        else:
            outcome = "passed"
        totals[outcome] += 1
        per_module[module][outcome] += 1

# reason -> class -> [members]
skipped = collections.defaultdict(lambda: collections.defaultdict(list))
for path in sorted(glob.glob("**/build/open-test-reports/*/*.xml", recursive=True)):
    module = path.split("/build/open-test-reports/")[0]
    started = {}
    for el in ET.parse(path).getroot():
        kind = local(el.tag)
        if kind == "started":
            started[el.get("id")] = (el.get("name"), el.get("parentId"))
        elif kind == "finished":
            result = next((c for c in el if local(c.tag) == "result"), None)
            if result is None or result.get("status") not in ("SKIPPED", "ABORTED"):
                continue
            reason = ""
            for c in result.iter():
                if local(c.tag) == "reason" and (c.text or "").strip():
                    reason = c.text.strip()
                elif local(c.tag) == "throwable" and not reason:
                    reason = (c.text or "").strip()
            reason = (reason.splitlines() or ["no reason reported"])[0][:160]
            chain, cur = [], el.get("id")
            while cur in started:
                name, parent = started[cur]
                chain.append(name)
                cur = parent
            chain = list(reversed(chain))[1:]  # drop engine root
            owner = f"{module}:{chain[0] if chain else '?'}"
            member = "/".join(chain[1:]) or "<whole class>"
            skipped[f"{result.get('status')}: {reason}"][owner].append(member)

print("=" * 30, "Per-module test results", "=" * 30)
for module, c in sorted(per_module.items()):
    print(f"{module}: {sum(c.values())} tests, {c['passed']} passed, {c['failed']} failed, {c['skipped']} skipped")
print("=" * 30, "Skipped tests by reason", "=" * 30)
for reason, owners in sorted(skipped.items(), key=lambda kv: -sum(map(len, kv[1].values()))):
    n = sum(map(len, owners.values()))
    listing = "; ".join(f"{o}[{', '.join(m)}]" for o, m in sorted(owners.items()))
    print(f"SKIPPED ({n}) {reason} -> {listing}")
print("=" * 30, "Overall", "=" * 30)
print(f"TOTAL: {sum(totals.values())} tests, {totals['passed']} passed, {totals['failed']} failed, {totals['skipped']} skipped")
