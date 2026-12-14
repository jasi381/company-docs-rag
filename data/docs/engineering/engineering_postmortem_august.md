# Postmortem: Dashboard Outage on 12 August 2026

## Impact
Customers could not open dashboards for 97 minutes. 312 enterprise accounts were affected.

## Root Cause
An expired TLS certificate on the internal gateway blocked all dashboard queries. The renewal job had been disabled during a migration in June.

## Action Items
| Action | Owner | Due |
| --- | --- | --- |
| Alert 21 days before any certificate expires | Pipeline | 26 August 2026 |
| Re-enable the renewal job | Platform | 13 August 2026 |
