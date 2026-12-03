# Security policy

The `main` branch receives security fixes. The maintained development service uses a
separately reviewed release. Its current revision appears in `GET /api/health`.

Use GitHub's private vulnerability reporting form for suspected security issues. Include
the affected revision, the impact, and the minimum information needed to assess the
issue. Keep credentials, account records, and private deployment material outside
reports. [Report a vulnerability](https://github.com/srivilliamsai/revertguard/security/advisories/new)

If private reporting is unavailable, use the contact route listed on the maintainer's
GitHub profile to arrange a private report. [Maintainer profile](https://github.com/srivilliamsai)

## Triage and releases

The repository owner reviews incoming reports and the CodeQL, Scorecard, and dependency
queues weekly. Record an owner, priority, affected revision, due date, disposition, and
verification evidence for each finding in the appropriate private security record. Aim
to assess critical and high-severity reports within two working days and review the age
of open findings each week.

Block a release while a relevant critical or high-severity CodeQL or dependency finding
is unresolved. Treat missing scan evidence as unverified. The release workflow enforces
the npm high-severity threshold and requires a clean strict Python dependency audit
before it attests any bundle. Review the hosted CodeQL and supply-chain results for the
release revision separately. Document any approved, time-limited risk acceptance with
its owner, rationale, compensating controls, and review date.

Scorecard control findings have their own owners and evidence requirements. Track
branch protection and independent review with the repository owner, dependency updates
and the security policy with the maintainer, and additional fuzzing with the code owner.
Repository activity and the OpenSSF Best Practices badge are assessed separately. Close
each item after the corresponding check or owner setting has verified the change.

Dependabot proposes weekly npm, uv, and GitHub Actions updates. Review lockfile, action
commit SHA, and action runtime changes before merging. Private reporting, Dependabot
alerts and security updates, and branch rules require repository-owner configuration.
[GitHub security settings](https://docs.github.com/en/code-security/getting-started/securing-your-repository)
