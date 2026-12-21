# Repository Guidelines

## Project Structure

Start with `TEST TECHINIQUE.md`, the French brief for two WhatsApp exercises. The root also contains fictional lab reports (`bilan-P01.pdf`, `bilan-P02.pdf`) and matching prescriptions (`ordonnance-P01.pdf`, `ordonnance-P02.pdf`). Preserve these filenames so tests can pair fixtures by patient ID.

When adding code, consider `src/orders/` for PIOLET and `src/prescriptions/` for prescription delivery. Mirror these directories under `tests/`. Keep shared WhatsApp integration code separate from each workflow’s business rules.

## Development Commands

Run these PowerShell commands from the project root to review the brief and list the fixtures.

```powershell
Get-Content -LiteralPath '.\TEST TECHINIQUE.md'
Get-ChildItem -File -Filter '*.pdf' | Sort-Object Name
```

The brief leaves the stack open. No build, start, or test scripts exist yet. As you implement each exercise, add setup and run commands to `README.md`. Identify each deliverable and distinguish commands you verified from proposed steps.

## Coding Style and Configuration

Use the chosen language’s standard formatter and indentation defaults. Preserve catalogue codes `STD`, `HYD`, and `MINI`. Keep WhatsApp numbers and authorized prescription mappings configurable without source edits. Exclude credentials and real patient data from commits and logs.

## Testing Guidelines

No test framework or coverage threshold is configured. Name tests by expected behavior, such as `rejects_superseded_quote`.

- **Orders** — Request 7 m² of standard panels and expect three panels. Switch to five HYD panels for €74.00. Verify that only confirmation of the replacement quote reserves stock. Exercise both text and voice in the same WhatsApp thread.
- **Prescriptions** — Verify the sender and doctor’s authorization before replying in the original thread. Test both patient IDs, unknown senders, and duplicate deliveries. Replaying a message must never send a second prescription.

## Delivery and Review

In `infra/main.tf`, parameterize the Google Cloud project, region, and image. Show how the application service uses its runtime identity. Document a GitLab CI/CD pipeline or provide a GitHub Actions example based on the actual project.

No Git history is available here. Use short imperative commit subjects such as `Reject superseded quotes`. In pull requests, identify the exercise, describe the behavior change, link relevant issues, and list checks performed. Redact any WhatsApp demo evidence.
