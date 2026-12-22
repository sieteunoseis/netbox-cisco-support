# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

## [1.2.3] - 2026-12-22

### Fixed
- Intermittent "Failed to authenticate with Cisco API (HTTP 401 ... client secret ... is invalid)" (#7): opening **Settings** overwrote the client secret in the running NetBox process with the `********` mask, so that worker sent the mask to Cisco once its cached token expired. The Settings form now masks a copy of the configuration

## [1.2.2] - 2026-12-16

### Fixed
- "Synced … ago" badges on the device tab showed stray text such as `2026-12-16 14:11:53">`: the hover text used NetBox's `isodatetime` filter, which outputs HTML and broke the badge's `title` attribute. It now uses a plain date

## [1.2.1] - 2026-12-16

### Fixed
- `sync_interval: 0` now gives on-demand behavior again (#8): the device tab re-fetches stored product, EoX and coverage data once it is older than `cache_timeout` (default 300 seconds), as before 1.2.0. In 1.2.0, data stored on the first view was never refreshed unless someone clicked **Sync now**
- With a schedule, the device tab and lifecycle widget re-fetch stored data that is more than two intervals old (for example, when the worker has been down), instead of showing it indefinitely

## [1.2.0] - 2026-12-16

### Added
- Scheduled sync (#8): product info, EoX and contract coverage for every Cisco serial (stack members included) are fetched in bulk and stored in NetBox. The sync uses Cisco's batch endpoints (5, 20 and 75 serials per call), so 22 serials take 8 API calls
- `sync_interval` (minutes, default `1440`; `0` = manual only) and `sync_time` (`"HH:MM"` in NetBox's `TIME_ZONE`, default `"02:00"`) settings for how often and when the sync runs; `sync_request_delay` and `job_timeout` settings
- **Cisco Support → Sync** page: job, worker status, schedule, next and last run, stored-data counts, recent runs and a **Sync now** button
- **Sync now** button on the device tab re-fetches that device's data on the spot
- Scheduled Sync card on the Settings page
- `manage.py cisco_support_sync [serial ...]` for instances without a NetBox worker

### Changed
- The device tab reads product info, EoX and coverage from the stored data (shown with a "Synced … ago" badge) and only calls Cisco for serials not synced yet. Bugs, security advisories and software suggestions are still fetched live
- Coverage now comes from the coverage summary API, which adds contract and warranty details; stack member coverage reuses the stored rows
- The lifecycle dashboard widget uses stored EoX data and batches any remaining serials 20 per call (was one call per serial)

## [1.1.1] - 2026-12-16

### Fixed
- Settings page "About" showed a hardcoded `Version: 1.0.0`; it now shows the installed version (#7)
- Cisco OAuth token requests now retry up to 3 times on rate limiting (HTTP 429, honoring `Retry-After`), 5xx and network errors, instead of failing the whole page on one bad response (#7)
- "Failed to authenticate with Cisco API" now includes the cause (HTTP status and id.cisco.com error, e.g. `invalid_client` or rate limited) in the tab, Test Connection and logs (#7)

## [1.1.0] - 2026-11-17

### Added
- `tab_weight` setting (default `9003`) to control where this plugin's tab sits on object pages, so tab order can be set in config instead of code
- `top_level_menu` setting (default `True`); set `False` to list this plugin's menu items under the shared "Plugins" menu instead of its own top-level sidebar menu

### Changed
- Plugin display name shortened to "Cisco Support" (was "NetBox Cisco Support") so it matches the sidebar menu label

## [1.0.13] - 2026-06-17

### Fixed

- Cisco Support tab spinner hung indefinitely for non-superusers ([#6](https://github.com/sieteunoseis/netbox-cisco-support/issues/6)). The HTMX content endpoint (`DeviceCiscoSupportContentView`) required the admin-only `netbox_cisco_support.configure_ciscosupport` permission, so users with only `dcim.view_device` got a 403 on the data fetch. The endpoint now requires `dcim.view_device`, matching the tab's own permission. The `configure_ciscosupport` permission still gates the Settings page and nav menu, as intended.

## [1.0.12] - 2026-05-05

### Fixed

- Fix `ProgrammingError: relation "netbox_cisco_support_ciscosupport" does not exist` on NetBox 4.5+ when navigating to `/core/system/`. The unmanaged permission-anchor model is now flagged with `_netbox_private = True`, and a data migration sets `ObjectType.public = False` so NetBox's object-count loop excludes it.

## [1.0.5] - 2025-01-23

### Fixed

- Code formatting fixes for CI compliance

## [1.0.4] - 2025-01-23

### Added

- **Known Bugs Card (Keyword Search)** - Shows high-severity bugs (1-3) for the device type model
- **Version-Specific Bugs Card** - Shows bugs affecting the device's software version using `cc_series` custom field or product ID
- **Stack Coverage Display** - Shows coverage status for all stack members when device serial contains multiple serials
- Comma-separated serial number parsing for switch stacks
- "No critical bugs found" indicator when bug searches return empty results

### Changed

- Optimized database queries with `select_related()` for better performance
- Bug severity filtering done client-side (Cisco API severity parameter causes 500 errors)
- Improved template layout with collapsible cards for each data section

## [1.0.3] - 2025-01-22

### Fixed

- Fixed template packaging for PyPI distribution

## [1.0.2] - 2025-01-21

### Changed

- Renamed PyPI package to `netbox-cisco-support-api` (original name was taken)

## [1.0.1] - 2025-01-21

### Fixed

- Code formatting with black and isort for CI compliance

## [1.0.0] - 2025-01-21

### Added

- **Product Information**
  - Serial number-based product lookup
  - Product name, ID (PID), series, and category display
  - Orderable status indicator
  - Link to Cisco product support page

- **End-of-Life (EoX) Status**
  - End of Sale date
  - End of Software Maintenance date
  - End of Security Support date
  - Last Date of Support
  - Migration product recommendations

- **Security Advisories (PSIRT)**
  - Security advisories affecting the product
  - Severity badges (Critical, High, Medium, Low)
  - CVE references
  - Links to Cisco Security Advisory pages

- **Known Bugs**
  - Critical bugs (severity 1-3) for the product
  - Severity and status indicators
  - Links to Cisco Bug Search

- **Software Recommendations**
  - Suggested software releases from Cisco API

- **Configuration**
  - Configurable manufacturer pattern (regex)
  - API timeout and cache duration settings
  - Settings page with connection test

### Technical

- Built for NetBox 4.0+ (not compatible with NetBox 3.x)
- Python 3.10+ required
- OAuth2 client credentials authentication
- API response caching via Django cache framework
- Apache 2.0 license

[Unreleased]: https://github.com/sieteunoseis/netbox-cisco-support/compare/v1.0.4...HEAD
[1.0.4]: https://github.com/sieteunoseis/netbox-cisco-support/compare/v1.0.3...v1.0.4
[1.0.3]: https://github.com/sieteunoseis/netbox-cisco-support/compare/v1.0.2...v1.0.3
[1.0.2]: https://github.com/sieteunoseis/netbox-cisco-support/compare/v1.0.1...v1.0.2
[1.0.1]: https://github.com/sieteunoseis/netbox-cisco-support/compare/v1.0.0...v1.0.1
[1.0.0]: https://github.com/sieteunoseis/netbox-cisco-support/releases/tag/v1.0.0
