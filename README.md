# RunRollup — CI Cost Allocation for Agencies Running GitHub Actions Across Multiple Client Organizations

**Problem:** You manage GitHub Actions workflows across multiple independent client organizations or use external runner vendors. GitHub's native billing reports cover one organization at a time, leaving you to manually reconcile costs, attribute usage to the right client, and produce approval-ready invoices.

**Solution:** RunRollup is a local-first CLI tool that allocates GitHub Actions costs across your client base. It handles included-minutes allowances correctly per plan, flags variances against external runner invoices, and produces approval-ready cost packs (markdown summary + CSV export) — all processed locally with zero network calls.

---

## Who This Is For

- **Agency engineering managers** running GitHub Actions across ≥2 independent client orgs
- **Consultancies** with external runner vendor invoices (AWS CodeBuild, BuildJet, Namespace, etc.)
- **Multi-tenant infrastructure teams** needing cross-organization CI billing reconciliation

If you're doing cross-client CI showback or chargeback manually today, this is for you.

---

## Live Demo

**Try it now:** [https://runrollup.com/demo?utm_source=github&utm_medium=repo&utm_campaign=t1_ci_showback](https://runrollup.com/demo?utm_source=github&utm_medium=repo&utm_campaign=t1_ci_showback)

The demo runs entirely in your browser. It preloads synthetic examples (two client-org usage exports + one external runner invoice) and lets you paste your own CSVs for local-only processing. No data is uploaded; allocation logic runs client-side.

**Synthetic data disclaimer:** All example CSVs use fictional company names, repositories, and numbers. They demonstrate report structure only.

---

## Pilot Offer: $149/month

We're running a 30-day pilot for qualified teams:

- **What you get:** CLI tool + documentation + allocation methodology + synthetic examples + workflow templates
- **Cost:** $149/month during pilot (locked rate)
- **Qualification:** ≥2 independent client GitHub orgs OR external runner invoices + explicit pilot request
- **Request pilot access:** [https://runrollup.com/?utm_source=github&utm_medium=repo&utm_campaign=t1_ci_showback](https://runrollup.com/?utm_source=github&utm_medium=repo&utm_campaign=t1_ci_showback)

---

## How It Works

### 1. Export Usage from GitHub

For each client organization:

1. Navigate to **Organization Settings → Billing & Plans → Usage this month**
2. Click **Get usage report** → Download CSV
3. Save as `client-name-usage.csv`

(See [docs/allocation-methodology.md](docs/allocation-methodology.md) for export format details)

### 2. Run the CLI

```bash
python3 cli/runrollup.py \
  --usage client-a-usage.csv client-b-usage.csv \
  --runner-invoice external-runner-invoice.csv \
  --plan team \
  --output allocation-report.csv
```

### 3. Review the Allocation Pack

The CLI generates:

- **Markdown summary:** Per-client costs, included-minutes handling, variance flags
- **CSV export:** Approval-ready allocation with line items
- **Variance report:** Discrepancies between GitHub usage and external runner invoices

All processing is local — no network calls, no data uploaded.

---

## Example Workflow: Scheduled Usage Export

See [`examples/workflow.yml`](examples/workflow.yml) for a GitHub Actions workflow that:

1. Runs on a schedule (monthly or weekly)
2. Exports usage reports via GitHub CLI
3. Runs the RunRollup CLI
4. Uploads allocation pack as an artifact

---

## Search Terms (For Discovery)

- **GitHub Actions cost allocation multiple clients**
- **Cross organization CI billing**
- **Showback chargeback GitHub Actions**
- **Agency CI rebilling**
- **GitHub Actions billing reconciliation**
- **Multi-tenant CI cost tracking**
- **External runner invoice reconciliation**

---

## Documentation

- [Allocation Methodology](docs/allocation-methodology.md) — How minutes map to money, allowance handling, variance rules
- [CLI Reference](cli/runrollup.py) — Full CLI usage and options (see `--help`)
- [Example CSVs](examples/) — Synthetic usage exports and runner invoices

---

## Privacy & Local Processing

- **Zero network calls:** All allocation logic runs locally on your machine
- **No telemetry:** The CLI does not phone home, track usage, or send data anywhere
- **Your data stays yours:** CSVs are processed in-memory and written to local output files only

---

## Requirements

- Python 3.7+ (stdlib only, no external dependencies)
- GitHub organization billing admin access (to export usage reports)

---

## License

MIT License. See [LICENSE](LICENSE) for full text.

---

## Support

For pilot access, questions, or issues, visit [runrollup.com](https://runrollup.com/?utm_source=github&utm_medium=repo&utm_campaign=t1_ci_showback).
