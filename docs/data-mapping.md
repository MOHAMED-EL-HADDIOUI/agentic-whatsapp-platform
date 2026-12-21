# Medical fixture audit and patient mapping

**Finding.** Both fictional pairs are internally consistent. The documents establish a patient code for each file. Neither pair establishes a WhatsApp account or permission to transmit a document.

## Evidence from the pages

I opened each PDF independently with PyMuPDF, extracted the complete text in reading order, checked page objects and rendered every page for visual comparison. Each has one page with embedded text, a graphic rule and zero raster images. All four are text PDFs. None has scanned or mixed pages, embedded attachments or form fields. No OCR was needed.

| Root file | Visible heading | Patient field¹ | Independent body check | SHA-256 prefix² |
| --- | --- | --- | --- | --- |
| `bilan-P01.pdf` | Bilan fictif • P01 | P01 | Simulated result for the first case | `b5b98f31b4cb` |
| `ordonnance-P01.pdf` | Ordonnance fictive • P01 | P01 | Recipient line specifies P01 | `3c92063c67e6` |
| `bilan-P02.pdf` | Bilan fictif • P02 | P02 | Simulated result differs from the first case | `530e0710c5c2` |
| `ordonnance-P02.pdf` | Ordonnance fictive • P02 | P02 | Recipient line specifies P02 | `11f4eb628b26` |

¹ Every page labels this field `Identifiant patient fictif`. The title and field agree on each page. Both prescriptions also repeat the intended recipient in the body. All pages identify themselves as simulations. The prescriptions contain no treatment instructions.

² Prefixes identify the inspected copies for review only. All four full digests differ, including the two equal-length reports. Use full digests for integrity checks.

## Confirmed pairs and limits

- **P01** — `bilan-P01.pdf` corresponds to `ordonnance-P01.pdf`.
- **P02** — `bilan-P02.pdf` corresponds to `ordonnance-P02.pdf`.

There is exactly one report and one prescription per code in this set. No conflicting identifiers appeared. The shared footer number is a page number. The filenames corroborate the contents. Neither filenames, page numbers, file size nor result values are routing inputs.

The files provide no phone numbers, verified sender registrations, grant records, revocation state or unique encounter reference linking a particular report to a prescription version. A second prescription for the same patient would require an explicit selection by the doctor. Never pick the newest file by default.

## Proposed fixture enrollment

1. Keep the supplied files unchanged. Configure two distinct synthetic sender identities outside source control. Bind each to one patient within the doctor's configured business number.
2. Import each prescription into private storage. Verify its internal patient code against the selected patient, record the immutable object version and full digest, then require a separate doctor authorization. Start with no active grants.
3. For this closed demonstration set, register the two known report digests against their inspected patient codes. Require the sender, registered report and active authorization to agree. A renamed original should still match. A swapped, altered or unknown report must stop for review.
4. Exercise P01 and P02 independently and cross-send both reports as negative cases. Revoke a grant, replay a webhook and resubmit the same report under a new message ID. Expect no unauthorized or repeated send.

The digest allowlist limits the demo to exact fixture bytes. Re-encoded or new reports need a trusted enrollment or verification process. Never infer ownership from arbitrary PDF text. See the [medical workflow](architecture.md#medical-workflow) for dispatch controls.
