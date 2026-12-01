# Performance and security review — 1 December 2026

## Changes

- Native liquid dock captures the backdrop every 350 ms instead of 120 ms,
  reducing capture scheduling by about 66%. Selection animation remains separate.
  Captures pause while the app is not active; late captures are disposed.
- Icon imports load only Feather or Ionicons instead of the full icon package.
  Local Android export directory size fell from 18.41 to 14.62 MiB. This includes
  bundle and assets, not the native libraries or final APK.
- Expo build-properties enables release R8 minification and resource shrinking.
- Optional EAS `preview-arm64` profile targets only arm64-v8a. Use `preview` for
  broad architecture support. Production remains an app bundle.
- Compatible npm dependency updates removed the critical advisory.
- Added SQL-input and forged-administrator-header regression tests.
- Added frontend CI for lint, TypeScript, credential tests, high/critical npm
  advisories, and Android export. Existing backend CI includes secret scanning,
  dependency auditing, tests and deployment checks.

## Checks executed

- Existing backend suite: 105 discovered, 104 passed, one skipped on SQLite.
- Three additional security-input tests passed, including login SQL payload,
  search SQL payload, and forged role header denial.
- Frontend credential storage: 10 passed.
- Frontend lint and TypeScript: passed after changes.
- Android optimized export: passed.
- Python installed-package audit: no known vulnerabilities reported.
- npm production dependency audit: zero high/critical, three moderate findings
  through Expo -> @expo/fingerprint -> minimatch. The suggested automatic fix
  downgrades Expo from SDK 58 to SDK 52; it was not applied. The audit gate blocks
  high/critical findings; it is not a claim of zero moderate findings.
- Gitleaks repository-history and frontend source scans: no leaks detected.
- Django deployment check: passed with isolated production-shaped settings,
  including HTTPS origins, TLS PostgreSQL, Redis and secure cookies. This does
  not verify the actual hosting environment.

## Scope and outstanding verification

SQL request values examined in the API use Django ORM filtering. Administrative
endpoints enforce server permissions; signed media delivery rechecks account and
publication access. Client API addresses and Firebase client identifiers are
public configuration, not server credentials. Private credentials belong only
on the backend or in EAS credentials.

No production penetration test, APK build, installed-device frame-rate profiling,
100-user load test or live PostgreSQL test was performed in this review. The
moderate npm advisories remain open. A dependency scan or passing test suite
cannot establish that every vulnerability has been eliminated.

Rebuild to apply native release settings. Test scrolling behind the dock,
switching tabs, Moments playback, background/resume, login, notifications and
downloads on the intended Android phones. ARM64-only APKs cannot run on 32-bit
phones or x86 emulators.
