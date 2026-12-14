"""Writes the fictional Brightwave company documents and data/access_rules.json.

Run: python data/build_dataset.py   (needs requirements-dev.txt)
Each entry: doc_id -> (file type, sensitivity, allowed roles, last updated, Markdown body).
"""

import json
import re
from pathlib import Path

ALL = ["intern", "employee", "engineer", "hr_manager", "finance_manager", "legal_counsel", "executive"]
STAFF = ALL[1:]
ENG = ["engineer", "executive"]
HR = ["hr_manager", "executive"]
FIN = ["finance_manager", "executive"]
LEGAL = ["legal_counsel", "executive"]
EXEC = ["executive"]

DEPARTMENTS = {"company": "Company", "it": "IT", "hr": "HR", "finance": "Finance",
               "engineering": "Engineering", "legal": "Legal", "executive": "Executive"}

DOCS = {
# ---------------------------------------------------------------- company
"company_handbook": ("md", "public", ALL, "2026-01-12", """# Brightwave Employee Handbook

## Working Hours
Core hours are 10:00 to 16:00 local time. Outside core hours you can arrange your day with your manager.

## Code of Conduct
Treat colleagues, customers and partners with respect. Report concerns to your manager, to HR, or anonymously through the ethics line at extension 7700.

## Dress Code
There is no formal dress code. Closed shoes are required in the hardware lab.

## Company Results
Quarterly results are prepared by the finance team. Results are shared with staff only after the board approves a public statement.
"""),
"company_office_guide": ("txt", "public", ALL, "2026-02-03", """# Office Guide

## Building Access
Badges work from 07:00 to 21:00 on weekdays. Weekend access needs a request to facilities by Thursday noon.

## Meeting Rooms
Book rooms in the calendar. A room is released if nobody checks in within 10 minutes.

## Visitors
Register visitors one day ahead. Hosts must collect visitors from reception and stay with them at all times.

## Parking
There are 40 parking bays, offered first come, first served. Electric vehicle bays have a four hour limit.
"""),
"it_security_awareness": ("docx", "public", ALL, "2026-03-18", """# Security Awareness Guide

## Passwords
Passwords must have at least 14 characters. Use the company password manager and never reuse a password. Multi-factor authentication is mandatory on every account.

## Phishing
Forward suspicious email to phish@brightwave.example and then delete it. Do not click links or open attachments.

## Lost Devices
Report a lost or stolen laptop or phone to the security desk within 1 hour. The security desk wipes the device remotely.

## Data Classification
| Level | Meaning | Who may read it |
| --- | --- | --- |
| Public | Safe for anyone in the company | All staff and interns |
| Internal | Day to day company information | Employees, not interns |
| Confidential | Sensitive to one function | Named roles only |
| Restricted | Serious harm if leaked | Executives and named roles |
"""),
"company_holiday_calendar": ("pdf", "public", ALL, "2025-12-01", """# Holiday Calendar 2026

## Company Holidays
The office is closed on these days.

| Holiday | Date | Day |
| --- | --- | --- |
| New Year's Day | 1 January 2026 | Thursday |
| Spring Holiday | 6 April 2026 | Monday |
| Labour Day | 1 May 2026 | Friday |
| Founders Day | 14 August 2026 | Friday |
| Winter Break | 24 to 31 December 2026 | Thursday to Thursday |

## Working on a Holiday
Anyone asked to work on a company holiday receives one and a half days of time off in lieu.
"""),
"company_org_overview": ("md", "public", ALL, "2026-04-20", """# Organisation Overview

## Departments
Brightwave builds energy monitoring software for commercial buildings. It has four departments: Engineering, Finance, Human Resources and Legal.

## Leadership
| Role | Name |
| --- | --- |
| Chief Executive Officer | Mara Lindqvist |
| Chief Financial Officer | Tobias Renner |
| Chief Technology Officer | Anika Rao |
| General Counsel | Samuel Osei |

## Offices
The head office is in Rotterdam. Engineering also has a hub in Pune.
"""),
# ---------------------------------------------------------------- it
"it_support_guide": ("md", "public", ALL, "2026-07-01", """# IT Support Guide

## Getting Help
Open a ticket at help.brightwave.example or call extension 4357. The IT desk is staffed from 08:00 to 18:00.

## Software Requests
Request software through the IT catalogue. Standard applications are installed within 1 working day. New applications need a security review, which takes 10 working days.

## Laptop Replacement
Laptops are replaced every 4 years.
"""),
"it_admin_access": ("docx", "confidential", ENG, "2026-09-09", """# Privileged Access Procedure

## Requesting Access
Production administrator access is granted for at most 8 hours at a time. A second engineer must approve each request.

## Break Glass Account
The emergency account is stored in the sealed vault named Kestrel. Using it pages the Chief Technology Officer.

## Reviews
All privileged access is reviewed every quarter.
"""),
# ---------------------------------------------------------------- hr
"hr_travel_policy": ("pdf", "public", ALL, "2026-05-06", """# Travel and Expense Policy

## Booking Travel
Book flights and hotels through the TripDesk portal at least 14 days before departure. Economy class is standard. Premium economy is allowed on flights longer than 8 hours.

## Meals
Employees can claim up to $75 per day for meals while travelling. Alcohol is not reimbursed. Receipts are required for any single meal above $25.

## Hotels
Hotel limits depend on the city tier.

| City tier | Examples | Nightly limit |
| --- | --- | --- |
| Tier 1 | London, New York, Singapore | $260 |
| Tier 2 | Berlin, Pune, Madrid | $180 |
| Tier 3 | All other cities | $130 |

## Ground Transport
Use public transport where practical. Taxis are reimbursed for airport transfers and for travel after 21:00. Personal car use is paid at $0.58 per kilometre.
"""),
"hr_leave_policy": ("docx", "public", ALL, "2026-01-30", """# Leave Policy

## Annual Leave
Full-time employees receive 25 days of annual leave each year. Up to 5 unused days carry over and expire on 31 March.

## Sick Leave
Tell your manager before 09:30 on the first day. A doctor's note is needed from the fourth consecutive day.

## Parental Leave
| Parent | Paid weeks | Unpaid weeks |
| --- | --- | --- |
| Primary caregiver | 20 | 12 |
| Secondary caregiver | 8 | 4 |

Parental leave must start within 12 months of birth or adoption.

## Bereavement Leave
Employees may take 5 paid days for an immediate family member and 2 paid days for other relatives.
"""),
"hr_remote_work_policy": ("md", "public", ALL, "2026-02-25", """# Remote Work Policy

## Eligibility
Staff may work remotely up to 3 days per week after completing probation. Interns may work remotely 1 day per week with their mentor's agreement.

## Home Office Equipment
Brightwave pays a one-time allowance of $600 for a desk, chair or monitor.

## Working Abroad
Working from another country is limited to 20 working days per calendar year. Request approval from HR 30 days ahead because of tax and social security rules.

## Security at Home
Use the company VPN and lock your screen whenever you step away.
"""),
"hr_benefits_guide": ("pdf", "internal", STAFF, "2026-01-15", """# Benefits Guide

## Health Insurance
Medical cover starts on the first day of employment. Brightwave pays 85 percent of the premium for employees and 60 percent for dependants.

## Pension
Brightwave matches pension contributions up to 6 percent of salary. Matched contributions vest after 2 years.

## Learning Budget
Each employee can spend $1,500 per year on courses, books and conferences. Unspent budget does not carry over.

## Wellbeing
| Benefit | Annual amount |
| --- | --- |
| Gym or sport | $400 |
| Counselling sessions | 8 sessions |
| Eye test and glasses | $150 |
"""),
"hr_intern_program": ("md", "public", ALL, "2026-03-02", """# Intern Programme Guide

## Programme Length
Internships last 12 weeks and start in January, May or September.

## Mentors
Every intern has a mentor and a weekly one-to-one. The mentor gives a written mid-point review in week 6.

## Stipend
Interns receive a stipend of $2,400 per month, paid on the 25th.

## Final Presentation
Interns present their project to the department in week 12.
"""),
"hr_performance_review": ("docx", "internal", STAFF, "2026-06-10", """# Performance Review Process

## Review Cycle
Reviews happen twice a year, in March and September. Self-assessments are due two weeks before the review meeting.

## Rating Scale
| Rating | Label | Meaning |
| --- | --- | --- |
| 5 | Outstanding | Exceeds every goal |
| 4 | Strong | Exceeds some goals |
| 3 | Solid | Meets goals |
| 2 | Developing | Misses some goals |
| 1 | Unsatisfactory | Misses most goals |

## Improvement Plans
A rating of 2 or lower for two cycles in a row starts a 60 day improvement plan.
"""),
"hr_salary_bands": ("pdf", "restricted", HR, "2026-04-01", """# Salary Bands 2026

## Engineering Bands
| Level | Title | Minimum | Maximum |
| --- | --- | --- | --- |
| E1 | Junior Engineer | $58,000 | $72,000 |
| E2 | Engineer | $74,000 | $96,000 |
| E3 | Senior Engineer | $98,000 | $128,000 |
| E4 | Staff Engineer | $130,000 | $165,000 |

## Business Bands
| Level | Title | Minimum | Maximum |
| --- | --- | --- | --- |
| B1 | Associate | $48,000 | $60,000 |
| B2 | Specialist | $62,000 | $81,000 |
| B3 | Manager | $84,000 | $115,000 |

## Adjustments
Offers above the band maximum need approval from the Chief Financial Officer.
"""),
"hr_recruiting_playbook": ("md", "confidential", HR, "2026-05-22", """# Recruiting Playbook

## Interview Stages
Candidates go through a screening call, a skills exercise, a panel interview and a values interview.

## Referral Bonus
The referral bonus is $2,000, paid after the new hire completes 90 days.

## Offer Rules
Recruiters may offer a sign-on bonus of up to $8,000 without extra approval. Offers expire after 7 days.
"""),
"hr_investigations_log": ("docx", "restricted", ["hr_manager", "legal_counsel", "executive"], "2026-09-30", """# Workplace Investigations Log

## Case HR-2031
A harassment complaint in the Pune office was upheld in July 2026. The outcome was a final written warning.

## Case HR-2044
An expense fraud allegation in the sales support team was opened in August 2026. The amount under review is $11,300. The case is still open.

## Handling Rules
Only HR managers, legal counsel and executives may discuss open cases.
"""),
# ---------------------------------------------------------------- finance
"finance_q3_report": ("pdf", "restricted", FIN, "2026-10-19", """# Q3 2026 Financial Report

## Summary
Q3 revenue was $18.4 million, up 12 percent from Q2. Operating margin was 21 percent.

## Revenue by Region
| Region | Revenue | Growth vs Q2 |
| --- | --- | --- |
| Europe | $9.1 million | 9 percent |
| North America | $6.2 million | 15 percent |
| Asia Pacific | $3.1 million | 17 percent |

## Costs
Cloud hosting cost $1.9 million, 8 percent over plan. Headcount cost $7.8 million, on plan.

## Outlook
Finance expects Q4 revenue between $19.0 million and $19.8 million.
"""),
"finance_q2_report": ("pdf", "restricted", FIN, "2026-07-20", """# Q2 2026 Financial Report

## Summary
Q2 revenue was $16.4 million, up 6 percent from Q1. Operating margin was 19 percent.

## Revenue by Region
| Region | Revenue | Growth vs Q1 |
| --- | --- | --- |
| Europe | $8.3 million | 5 percent |
| North America | $5.4 million | 8 percent |
| Asia Pacific | $2.7 million | 7 percent |

## Costs
Cloud hosting cost $1.7 million. Headcount cost $7.5 million.

## Outlook
Finance expects Q3 revenue between $17.5 million and $18.2 million.
"""),
"finance_budget_2027": ("docx", "restricted", FIN, "2026-11-12", """# Budget Plan 2027

## Headline Numbers
The 2027 operating budget is $68 million, with a hiring plan of 34 new roles.

## Department Budgets
| Department | 2027 budget | Change from 2026 |
| --- | --- | --- |
| Engineering | $31 million | +14 percent |
| Human Resources | $6 million | +3 percent |
| Legal | $5 million | +10 percent |
| Finance | $4 million | 0 percent |

## Savings Targets
Cloud hosting must fall by $1.2 million through reserved capacity.
"""),
"finance_procurement_policy": ("md", "internal", STAFF, "2026-03-27", """# Procurement Policy

## Approval Limits
| Purchase amount | Approver |
| --- | --- |
| Up to $1,000 | Line manager |
| $1,001 to $10,000 | Department head |
| $10,001 to $50,000 | Chief Financial Officer |
| Above $50,000 | Chief Executive Officer |

## Competitive Quotes
Purchases above $10,000 need three written quotes.

## Preferred Vendors
Use a preferred vendor when one exists. The list is kept in the purchasing portal.
"""),
"finance_expense_faq": ("txt", "public", ALL, "2026-05-08", """# Expense Reimbursement FAQ

## How do I submit a claim?
Upload receipts in the Spendly app and choose the right cost centre. Claims must be submitted within 30 days of the purchase.

## When am I paid back?
Approved claims are paid with the next payroll run, on the 25th of each month.

## What if I lost the receipt?
Complete a missing receipt form. You may use this form twice per calendar year.

## Who approves my claim?
Your line manager approves claims up to $500. Larger claims also need the department head.
"""),
"finance_vendor_payments": ("docx", "confidential", ["finance_manager", "legal_counsel", "executive"], "2026-08-14", """# Vendor Payment Register

## Payment Terms
Standard payment terms are net 45 days. Early payment earns a 2 percent discount with participating vendors.

## Largest Vendors
| Vendor | Service | Annual spend |
| --- | --- | --- |
| Nimbus Cloud | Hosting | $7.2 million |
| Halden Security | Penetration testing | $640,000 |
| Orbit Staffing | Contractors | $1.1 million |

## Disputed Invoices
Invoice OS-8817 from Orbit Staffing for $92,000 is in dispute over unapproved overtime.
"""),
"finance_cash_forecast": ("pdf", "restricted", FIN, "2026-11-02", """# Cash Flow Forecast

## Cash Position
Cash on hand was $22.6 million at the end of October 2026. The runway is 19 months at the current burn rate.

## Credit Facility
Brightwave has an undrawn credit line of $10 million with Maas Bank. The line expires in June 2028.

## Risks
A delay in two enterprise renewals would reduce December cash by $1.4 million.
"""),
# ---------------------------------------------------------------- engineering
"engineering_onboarding": ("md", "public", ALL, "2026-04-11", """# Engineering Onboarding

## First Day
Collect your laptop, set up multi-factor authentication and join the #eng-help channel.

## Development Setup
Run `make bootstrap` in the platform repository. Setup takes about 40 minutes. The local dashboard runs on port 8420.

## First Pull Request
New engineers open a first pull request by the end of week 1. Every pull request needs one approving review.

## Who to Ask
Post setup problems in #eng-help. The platform team replies within 4 working hours.
"""),
"engineering_incident_runbook": ("md", "confidential", ENG, "2026-07-08", """# Incident Response Runbook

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
"""),
"engineering_api_limits": ("md", "public", ALL, "2026-06-01", """# Public API Limits

## Rate Limits
| Plan | Requests per minute | Daily quota |
| --- | --- | --- |
| Free | 60 | 5,000 |
| Team | 600 | 100,000 |
| Enterprise | 3,000 | Unlimited |

## Exceeding a Limit
The API returns HTTP 429 with a Retry-After header. Clients should use exponential backoff.

## API Versions
Each API version is supported for 24 months after its successor is released.
"""),
"engineering_deployment_guide": ("docx", "confidential", ENG, "2026-08-21", """# Deployment Guide

## Release Schedule
Production deploys run Monday to Thursday between 09:00 and 15:00. Friday deploys need approval from the Chief Technology Officer.

## Canary Process
Each release goes to 5 percent of traffic for 30 minutes. It moves to all traffic only when the error rate stays below 0.5 percent.

## Rollback
Run `deployctl rollback --to previous`. A rollback normally finishes in 4 minutes.
"""),
"engineering_architecture": ("pdf", "confidential", ENG, "2026-05-29", """# Platform Architecture

## Ingestion Service
Meters send readings over MQTT. The ingestion service is written in Go and handles 45,000 messages per second.

## Storage
Readings are stored in TimescaleDB and kept hot for 90 days. Older data moves to object storage in Parquet format.

## Service Ownership
| Service | Owner team | Language |
| --- | --- | --- |
| Ingestion | Pipeline | Go |
| Dashboard | Experience | TypeScript |
| Billing | Commerce | Kotlin |
| Alerts | Pipeline | Go |
"""),
"engineering_postmortem_august": ("md", "confidential", ENG, "2026-08-19", """# Postmortem: Dashboard Outage on 12 August 2026

## Impact
Customers could not open dashboards for 97 minutes. 312 enterprise accounts were affected.

## Root Cause
An expired TLS certificate on the internal gateway blocked all dashboard queries. The renewal job had been disabled during a migration in June.

## Action Items
| Action | Owner | Due |
| --- | --- | --- |
| Alert 21 days before any certificate expires | Pipeline | 26 August 2026 |
| Re-enable the renewal job | Platform | 13 August 2026 |
"""),
"engineering_error_codes": ("txt", "internal", STAFF, "2026-06-17", """# Error Code Reference

## Authentication Errors
BW-1001: the access token has expired. Request a new token.
BW-1002: the API key was revoked. Create a new key in the admin console.

## Metering Errors
BW-4012: the meter clock differs from server time by more than 5 minutes. Resynchronise the meter with NTP.
BW-4019: a reading was sent twice. The duplicate is ignored and no action is needed.

## Billing Errors
BW-7003: the invoice currency does not match the contract. Contact the billing team.
"""),
# ---------------------------------------------------------------- legal
"legal_privacy_policy": ("pdf", "public", ALL, "2026-02-14", """# Privacy Policy Summary

## Personal Data We Hold
Brightwave holds names, work contact details and login records for customer users.

## Data Subject Requests
Forward any request to see or delete personal data to privacy@brightwave.example the same day. The company must answer within 30 days.

## Breach Reporting
Report a suspected personal data breach to the privacy team immediately. The regulator must be notified within 72 hours.
"""),
"legal_nda_guidelines": ("docx", "internal", STAFF, "2026-03-11", """# NDA Guidelines

## When You Need an NDA
Sign a non-disclosure agreement before sharing product roadmaps, pricing or source code with anyone outside the company.

## Standard Terms
The standard agreement is mutual and lasts 3 years. Legal must review any change to the template.

## Who Can Sign
Directors and above may sign the unchanged template. Only the General Counsel may sign a modified version.
"""),
"legal_data_retention": ("md", "internal", STAFF, "2026-04-28", """# Data Retention Schedule

## Retention Periods
| Record type | Keep for |
| --- | --- |
| Customer contracts | 7 years after expiry |
| Support tickets | 3 years |
| Job applications | 12 months |
| Security camera footage | 30 days |

## Legal Holds
Never delete records under a legal hold, even when the retention period has passed.

## Deletion
System owners confirm deletion to the legal team every January.
"""),
"legal_litigation_summary": ("pdf", "restricted", LEGAL, "2026-10-05", """# Litigation Summary

## Voltaic Systems v. Brightwave
Voltaic Systems claims infringement of one patent on load forecasting. The claimed damages are $4.5 million. Trial is set for March 2027.

## Former Contractor Claim
A former contractor seeks $130,000 for unpaid overtime. Counsel recommends settling below $60,000.

## Reserves
The legal reserve for 2026 is $1.8 million.
"""),
"legal_vendor_contracts": ("docx", "confidential", ["legal_counsel", "finance_manager", "executive"], "2026-07-15", """# Vendor Contract Terms

## Liability Caps
Vendor liability is capped at 12 months of fees. Data breaches carry a separate cap of $5 million.

## Termination
| Vendor | Notice period | Renewal date |
| --- | --- | --- |
| Nimbus Cloud | 180 days | 1 February 2027 |
| Halden Security | 60 days | 1 September 2027 |
| Orbit Staffing | 30 days | Rolling monthly |

## Audit Rights
Brightwave may audit any vendor that processes personal data once per year.
"""),
# ---------------------------------------------------------------- executive
"executive_acquisition_memo": ("pdf", "restricted", EXEC, "2026-11-20", """# Project Heron: Acquisition Memo

## Target
Project Heron is the proposed purchase of GridSense, a forecasting company with 41 staff.

## Terms
The offer is $27 million, made up of 70 percent cash and 30 percent shares. Exclusivity ends on 31 January 2027.

## Risks
Two GridSense customers generate 55 percent of its revenue.
"""),
"executive_board_minutes": ("docx", "restricted", EXEC, "2026-10-28", """# Board Minutes, 27 October 2026

## Decisions
The board approved the share buyback of $3 million. The board deferred the Singapore office until 2028.

## Leadership Succession
Mara Lindqvist will step down as Chief Executive Officer in June 2027. The search firm starts in January.

## Next Meeting
The next board meeting is on 19 January 2027.
"""),
# Deliberately has no access rule: the pipeline must treat it as most restrictive.
"finance_reorg_draft": ("md", None, None, None, """# Draft: Finance Team Reorganisation

## Proposal
Merge the payroll and accounts payable teams by April 2027. The merger removes 3 positions.

## Status
This draft has not been reviewed or classified.
"""),
}

ROOT = Path(__file__).parent


def blocks(markdown):
    """Yield (kind, value) for the small Markdown subset used above."""
    for block in re.split(r"\n\s*\n", re.sub(r"^(#+ .*)$", r"\n\1\n", markdown, flags=re.M).strip()):
        block = block.strip()
        if heading := re.match(r"(#+) (.*)", block):
            yield len(heading[1]), heading[2]
        elif block.startswith("|"):
            rows = [[c.strip() for c in line.strip("|").split("|")] for line in block.splitlines()]
            yield "table", [rows[0], *rows[2:]]
        else:
            yield "text", " ".join(block.splitlines())


def write_pdf(path, markdown):
    from fpdf import FPDF

    pdf = FPDF()
    pdf.add_page()
    for kind, value in blocks(markdown):
        if kind == "table":
            pdf.set_font("Helvetica", size=10)
            with pdf.table(line_height=6) as table:
                for row in value:
                    table.row(row)
            pdf.ln(3)
        else:
            size = {1: 18, 2: 14}.get(kind, 10)
            pdf.set_font("Helvetica", "B" if kind != "text" else "", size)
            pdf.multi_cell(0, size * 0.5 + 1, value, new_x="LMARGIN", new_y="NEXT")
            pdf.ln(2)
    pdf.output(str(path))


def write_docx(path, markdown):
    from docx import Document

    doc = Document()
    for kind, value in blocks(markdown):
        if kind == "table":
            table = doc.add_table(rows=0, cols=len(value[0]), style="Table Grid")
            for row in value:
                for cell, text in zip(table.add_row().cells, row):
                    cell.text = text
        elif kind == "text":
            doc.add_paragraph(value)
        else:
            doc.add_heading(value, 0 if kind == 1 else kind)
    doc.save(path)


def main():
    rules = {}
    for doc_id, (ext, sensitivity, roles, updated, body) in DOCS.items():
        folder = doc_id.split("_")[0]
        path = ROOT / "docs" / folder / f"{doc_id}.{ext}"
        path.parent.mkdir(parents=True, exist_ok=True)
        if ext == "pdf":
            write_pdf(path, body)
        elif ext == "docx":
            write_docx(path, body)
        else:
            path.write_text(body, encoding="utf-8")
        if roles:
            rules[doc_id] = {"department": DEPARTMENTS[folder], "sensitivity": sensitivity,
                             "allowed_roles": roles, "last_updated": updated}
    (ROOT / "access_rules.json").write_text(json.dumps(rules, indent=2) + "\n")
    print(f"{len(DOCS)} documents, {len(rules)} with access rules")


if __name__ == "__main__":
    main()
