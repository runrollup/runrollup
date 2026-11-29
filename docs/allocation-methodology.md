# RunRollup Cost Allocation Methodology

## Overview

RunRollup allocates GitHub Actions costs across multiple independent client organizations while correctly handling included-minutes allowances and external runner invoices.

---

## GitHub Actions Pricing (as of 2026)

GitHub charges for Actions minutes consumed beyond the included monthly allowance. Pricing varies by runner OS:

| Runner OS | Price per Minute (USD) |
|-----------|------------------------|
| Linux     | $0.008                 |
| Windows   | $0.016                 |
| macOS     | $0.08                  |

**Note:** Verify current pricing at [GitHub Actions pricing](https://docs.github.com/en/billing/managing-billing-for-github-actions/about-billing-for-github-actions).

---

## Included Minutes by Plan

GitHub includes free minutes monthly based on your plan:

| Plan       | Included Minutes/Month |
|------------|------------------------|
| Free       | 2,000                  |
| Team       | 3,000                  |
| Enterprise | 50,000                 |

**Key behavior:** Included minutes apply to Linux runners only. Windows and macOS minutes are billed at a multiplier:
- Windows: 2x (1 minute = 2 Linux-equivalent minutes against allowance)
- macOS: 10x (1 minute = 10 Linux-equivalent minutes against allowance)

RunRollup accounts for this by converting all minutes to Linux-equivalents when deducting from the allowance.

---

## Allocation Algorithm

### 1. Aggregate Usage Per Client

For each client organization, sum total minutes consumed by runner OS type. Clients are inferred from the `Repository` field in GitHub usage exports (org/repo format).

### 2. Distribute Included Minutes Proportionally

The monthly included-minutes allowance is distributed across clients based on their share of total usage:

```
client_included_minutes = (client_total_minutes / all_clients_total_minutes) × plan_included_minutes
```

This ensures clients consuming more CI resources get a proportionally larger share of the free allowance.

### 3. Calculate Billable Minutes

For each client, deduct their allocated included minutes from their total usage:

```
billable_minutes = max(0, total_minutes - included_minutes)
```

Included minutes are applied to the lowest-cost OS first (Linux), then Windows, then macOS.

### 4. Calculate GitHub Actions Cost

Multiply billable minutes by the per-minute rate for each OS:

```
github_cost = Σ (billable_minutes_per_os × rate_per_os)
```

### 5. Add External Runner Costs

If an external runner invoice CSV is provided, match rows to clients by the `Client` field and add the `Total Cost` to the GitHub Actions cost.

### 6. Produce Allocation Pack

Output files:
- **CSV:** Per-client line items (total minutes, included minutes, billable minutes, costs)
- **Markdown summary:** Human-readable report with OS breakdowns

---

## GitHub Usage Export Format

RunRollup expects GitHub billing usage export CSVs with these columns:

| Column         | Description                                      |
|----------------|--------------------------------------------------|
| Date           | Usage date (YYYY-MM-DD)                          |
| Product        | "Actions" (or "Packages", "Storage" — ignored)   |
| SKU            | Compute SKU (e.g., "Compute - UBUNTU")           |
| Unit Type      | "minute"                                         |
| Quantity       | Minutes consumed                                 |
| Price Per Unit | Per-minute rate (USD)                            |
| Repository     | Repository slug (org/repo)                       |
| Workflow       | Workflow file path (.github/workflows/...)       |
| Job            | Job name                                         |
| Runner Type    | "hosted" or "self-hosted"                        |
| OS             | "Linux", "Windows", or "macOS"                   |

**How to export:**
1. Navigate to **Organization Settings → Billing & Plans → Usage this month**
2. Click **Get usage report** → Download CSV
3. Save as `client-name-usage.csv`

---

## External Runner Invoice Format

If you use external runner vendors (BuildJet, Namespace, AWS CodeBuild, etc.), provide an invoice CSV with:

| Column           | Description                          |
|------------------|--------------------------------------|
| Invoice Date     | Invoice date                         |
| Service          | Service name (e.g., "BuildJet")      |
| Description      | Line item description                |
| Client           | Client identifier (must match org)   |
| Minutes          | Minutes consumed                     |
| Rate per Minute  | Per-minute rate (USD)                |
| Total Cost       | Line item total (USD)                |

The `Client` field must match the GitHub organization name from the usage export.

---

## Variance Detection

RunRollup flags discrepancies when:
- A client appears in the external invoice but has no GitHub usage export
- A client has external runner minutes but no matching workflow in GitHub usage

Warnings are printed to stderr but do not block allocation.

---

## Example Calculation

**Setup:**
- Plan: Team (3,000 included minutes/month)
- Client A: 2,000 Linux minutes
- Client B: 4,000 Linux minutes
- Total: 6,000 minutes

**Allocation:**
- Client A included minutes: (2,000 / 6,000) × 3,000 = 1,000
- Client A billable minutes: 2,000 - 1,000 = 1,000
- Client A GitHub cost: 1,000 × $0.008 = $8.00

- Client B included minutes: (4,000 / 6,000) × 3,000 = 2,000
- Client B billable minutes: 4,000 - 2,000 = 2,000
- Client B GitHub cost: 2,000 × $0.008 = $16.00

**Total cost:** $24.00

---

## Limitations & Assumptions

1. **Single GitHub plan:** Assumes all client orgs are under one billing plan (not a mix of Free/Team/Enterprise)
2. **No runner multipliers in invoice:** External runner invoices report raw minutes, not Linux-equivalent multipliers
3. **No time-based allowance tracking:** Treats the monthly allowance as a bucket (doesn't track daily/weekly burn)
4. **Client inference from org name:** Requires repositories to follow `org/repo` naming; ambiguous repos will warn and skip

---

## Privacy & Local Processing

- **Zero network calls:** All allocation logic runs locally on your machine
- **No telemetry:** The CLI does not phone home, track usage, or send data anywhere
- **Your data stays yours:** CSVs are processed in-memory and written to local output files only

---

## Support

For questions, corrections, or pilot access, visit [runrollup.com](https://runrollup.com/).
