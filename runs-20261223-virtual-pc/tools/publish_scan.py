"""What would become public: every line added between two commits, searched for private data. Values that look like a secret are masked.

    python3 publish_scan.py <repo> <base> <tip>
"""
import collections
import re
import subprocess
import sys

repo, base, tip = sys.argv[1:4]
KINDS = {
    "secret": r"ghp_\w{20,}|github_pat_\w+|sk-[A-Za-z0-9_-]{20,}|AKIA[0-9A-Z]{16}|xox[abpr]-[\w-]{10,}|-----BEGIN [A-Z ]*PRIVATE KEY|eyJ[\w-]{15,}\.[\w-]{10,}|AIza[\w-]{30,}|glpat-[\w-]{15,}"
              r"|(?i:password|passwd|secret|token|api_?key)\s*[=:]\s*[\"']?[A-Za-z0-9!@#$%^&*_+-]{10,}",
    "his server": r"49\.249\.49\.219|51\.21\.151\.81|217\.217\.249\.81|13\.140\.57\.185|192\.168\.29\.\d+",
    "his host or firm": r"(?i)docketrun|terra-link|infraai|adminrms|its_vtech|rms_concord",
    "person": r"(?i)\b(?:rohit|manashree|sejal)\b",
    "his project": r"(?i)raisin|gatepass|rokotoko|sportsutsav|bni-app|substore|coke-people|cokeoven|infra-ai|lp-mills|jashn|dandi|sms-2|ems-dashboard|slr_videos|f9_material|stable_nodejs|solid-waste",
    "mail": r"[\w.+-]+@(?!example\.|anthropic\.com|users\.noreply)[\w-]+\.[a-z]{2,}",
    "home folder": r"/home/mercy",
}
diff = subprocess.run(["git", "-C", repo, "diff", "-U0", "--no-color", "--no-ext-diff", base, tip], capture_output=True, check=True).stdout.decode("utf-8", "replace")
hits, file, line, added = collections.defaultdict(list), "", 0, 0
for row in diff.splitlines():
    if row.startswith("+++ "):
        file = row[6:].split("\t")[0]
    elif row.startswith("@@"):
        line = int(re.search(r"\+(\d+)", row)[1]) - 1
    elif row.startswith("+"):
        line += 1
        added += 1
        for kind, pattern in KINDS.items():
            m = re.search(pattern, row)
            if m:
                shown = m[0][:6] + "..." if kind == "secret" else m[0]
                text = re.sub(r"[A-Za-z0-9+/_=-]{28,}", "<long>", row[1:].strip())
                hits[kind].append((file, line, shown, "" if kind == "secret" else text[:130]))
print(added, "added lines")
for kind in KINDS:
    found = hits[kind]
    print(f"\n== {kind}: {len(found)} lines in {len({f for f, *_ in found})} files")
    print("   " + ", ".join(f"{v} {n}x" for v, n in collections.Counter(s.lower() for _, _, s, _ in found).most_common(12)))
    for f, n, shown, text in found[:14]:
        print(f"   {f}:{n}  [{shown}] {text}")
names = subprocess.run(["git", "-C", repo, "diff", "--numstat", "--diff-filter=AM", base, tip], capture_output=True, text=True, check=True).stdout.splitlines()
binary = [n.split("\t")[2] for n in names if n.startswith("-\t-")]
print(f"\n== binary files added or changed: {len(binary)}")
print("\n".join("   " + b for b in binary[:40]))
