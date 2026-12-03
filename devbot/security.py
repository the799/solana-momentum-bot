"""Security scanner for Solidity memecoin contracts (pattern-based, static)."""

import re
from dataclasses import dataclass

SEVERITY = {"CRITICAL": 4, "HIGH": 3, "MEDIUM": 2, "LOW": 1, "INFO": 0}


@dataclass
class Finding:
    severity: str
    title: str
    detail: str
    remediation: str


PATTERNS = [
    # (regex, severity, title, detail, remediation)
    (r"function\s+mint\b", "HIGH", "Mint function present",
     "Contract can mint new tokens; verify authority and limits.",
     "Renounce mint authority or cap supply; use fixed supply."),
    (r"blacklist|isBlacklisted|_blacklist", "HIGH", "Blacklist capability",
     "Owner can blacklist addresses, blocking sells.",
     "Remove blacklist or make it transparent/time-limited."),
    (r"onlyOwner", "MEDIUM", "Owner privileges",
     "Owner has privileged functions; check centralization.",
     "Renounce ownership after launch or use timelock/multisig."),
    (r"function\s+pause|_pause\(\)", "LOW", "Pausable",
     "Contract can be paused; could freeze trading.",
     "Document pause authority; consider renouncing or timelock."),
    (r"delegatecall", "CRITICAL", "Delegatecall usage",
     "Delegatecall can execute arbitrary code.",
     "Avoid delegatecall in token contracts; audit thoroughly."),
    (r"selfdestruct", "CRITICAL", "Selfdestruct present",
     "Contract can be destroyed.",
     "Remove selfdestruct."),
    (r"tx\.origin", "MEDIUM", "tx.origin usage",
     "tx.origin can be exploited in phishing.",
     "Use msg.sender instead."),
    (r"block\.timestamp", "LOW", "Timestamp dependence",
     "Minor manipulation risk.",
     "Avoid relying on exact timestamp for critical logic."),
    (r"unchecked\s*\{", "LOW", "Unchecked arithmetic",
     "Overflow/underflow possible if not careful (Solidity >=0.8 usually safe).",
     "Verify Solidity version >=0.8 or explicit checks."),
    (r"function\s+setFee|setTax|setBuyTax|setSellTax", "MEDIUM", "Mutable fees",
     "Fees can be changed by owner; could be set to 100%.",
     "Cap fees in code and use timelock."),
    (r"maxTxAmount|maxTransaction", "LOW", "Max transaction limit",
     "May restrict sells; check fairness.",
     "Ensure limits apply equally and are reasonable."),
]


def scan_solidity(source: str) -> list:
    findings = []
    # Ownership centralization: count onlyOwner
    owner_count = len(re.findall(r"onlyOwner", source))
    if owner_count >= 3:
        findings.append(Finding("MEDIUM", "Multiple owner-gated functions",
            f"{owner_count} onlyOwner modifiers found.",
            "Reduce owner privileges; renounce when safe."))
    # Proxy pattern
    if re.search(r"Proxy|implementation|upgradeTo", source):
        findings.append(Finding("HIGH", "Proxy/upgradeable pattern",
            "Contract may be upgradeable; users trust implementation changes.",
            "Disclose upgradeability; consider timelock/governance."))
    # Reentrancy (limited): external call before state update heuristic
    if re.search(r"\.call\{value:", source) or re.search(r"\.transfer\(", source):
        findings.append(Finding("MEDIUM", "External call present",
            "External calls can enable reentrancy if state updated after.",
            "Follow checks-effects-interactions; use ReentrancyGuard."))
    # Mint authority retention heuristic
    if re.search(r"_mint\(", source) and not re.search(r"renounceMint|mintAuthority", source):
        findings.append(Finding("MEDIUM", "Minting without renounce path",
            "Minting exists but no explicit renounce mentioned.",
            "Add renounceMintAuthority and document it."))
    for rx, sev, title, detail, rem in PATTERNS:
        if re.search(rx, source, re.IGNORECASE):
            findings.append(Finding(sev, title, detail, rem))
    # Deduplicate by title
    seen = set()
    uniq = []
    for f in findings:
        if f.title in seen:
            continue
        seen.add(f.title)
        uniq.append(f)
    # sort by severity
    uniq.sort(key=lambda x: SEVERITY.get(x.severity, 0), reverse=True)
    return uniq


def scan_report(source: str) -> str:
    findings = scan_solidity(source)
    lines = ["=== Security Scan Report ==="]
    if not findings:
        lines.append("No obvious issues found (heuristic). Still audit professionally.")
        return "\n".join(lines)
    for f in findings:
        lines.append(f"[{f.severity}] {f.title}")
        lines.append(f"  Detail: {f.detail}")
        lines.append(f"  Remediation: {f.remediation}")
    lines.append(f"\nTotal findings: {len(findings)}")
    return "\n".join(lines)


def severity_score(findings: list) -> int:
    return sum(SEVERITY.get(f.severity, 0) for f in findings)