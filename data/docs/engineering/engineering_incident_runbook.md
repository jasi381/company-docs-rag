# Incident Response Runbook

## Severity Levels
| Severity | Definition | Response time |
| --- | --- | --- |
| SEV1 | Full outage or data loss | 15 minutes |
| SEV2 | Major feature unavailable | 1 hour |
| SEV3 | Minor fault with a workaround | 1 working day |

## Declaring an Incident
The on-call engineer opens an incident with `/incident declare` and names an incident commander.

## Customer Communication
For a SEV1, post the first status page update within 30 minutes and then update it every hour.

## After the Incident
Publish a blameless postmortem within 5 working days.
