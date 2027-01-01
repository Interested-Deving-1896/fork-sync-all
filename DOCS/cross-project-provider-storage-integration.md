

### 3.7 KOHO and Canada's Real-Time Rail (RTR)

Sources:
- https://www.koho.ca/
- https://github.com/kohofinancial
- https://github.com/PrivSec-dev/banking-apps-compat-report/issues/889
- https://help.koho.ca/en_us/what-are-real-time-rail-transfers-rknHE0s6Me
- https://www.payments.ca/systems-services/payment-systems/real-time-rail-payment-system
- https://www.payments.ca/kohos-vision-canadas-real-time-rail-and-financial-inclusion
- Payments Canada RTR participant directory: https://www.payments.ca/payment-resources/directories?field_directory_type=215

**Verified current evidence (observed 2026-12-30):**
- KOHO's help article, last updated December 15, 2026, describes personal-account RTR transfers using account, transit and institution numbers; it says transfers arrive in seconds, operate 24/7, and cannot be cancelled or reversed once sent. It states joint accounts are not yet eligible and that sending requires a verified account/device. It also says sending institution availability varies and should be checked in the KOHO app.
- Payments Canada's current RTR participant directory lists KOHO Financial Inc. (institution number 706) as a payment service provider and an **Indirect Settlement Participant**. This is materially different from being a direct settlement participant: indirect participants use a settlement agent for clearing and settlement.
- Payments Canada announced RTR is live and lists KOHO among key member-program contributors. Membership/participant status is not proof that a public developer API exists.
- KOHO's public GitHub organization currently exposes a small set of public repositories, including archived technical-reading/sample/plugin projects. Public GitHub presence is not evidence of a supported banking API, SDK, or production integration surface.
- The supplied PrivSec compatibility-report issue #889 is a third-party Android compatibility observation for KOHO app version 3.16.0 (build 2026021201), tested on a Pixel 10 Pro Fold in February 2026 and closed in March 2026. The reporter noted no issues; NFC payments were not tested. This is a narrow device/app-version observation, not an official KOHO support statement or a guarantee for other devices, OS versions, security configurations or RTR functions.

**Integration posture:**
- Model KOHO as a financial-services provider reference and RTR-enabled end-user institution/channel, not as an RTR operator or settlement participant that clears/settles directly.
- Model Payments Canada RTR as the national payment-system layer; KOHO's participant role, settlement agent relationship, app product feature, and any future API are distinct entities/capabilities.
- Separate public information from account-specific capabilities. Do not scrape or automate the KOHO app, infer account eligibility, or collect account/transit/institution numbers.
- No credential capture, account linking, payment initiation, transfer creation, cancellation/reversal claims, balance access, account aggregation, or money movement.
- A transfer's irreversibility and recipient/institution validation must be prominent in any future educational UX. Do not promise availability to every receiving institution or account type.
- Any API/SDK integration requires current official developer documentation, written permission/terms, privacy/security assessment, and separately authorized read-only scopes before any write capability is considered.

**Proposed UAAPI contracts (candidate names only):**
- `payments.rail-profile.v1` — rail identity, operator, operating model, participation/settlement role, rulebook/version and source evidence.
- `payments.participant-profile.v1` — institution identity, institution number, participant class, direct/indirect/settlement-only role, settlement-agent reference and effective dates.
- `payments.transfer-capability.v1` — provider/channel/account-type eligibility, send/receive capability, limits reference, availability, reversibility, supported identifiers and evidence timestamp. Never include actual customer account identifiers.
- `payments.provider-channel.v1` — distinguishes public API, partner API, consumer app and manual support channels; unknown remains unavailable/unsupported.

**Acceptance tests:**
- Fixture captures KOHO as indirect settlement participant, not direct.
- Negative test rejects promotion from participant directory listing to public API availability.
- Negative test rejects assuming all KOHO account types or all Canadian institutions support RTR.
- Negative test flags irreversible transfer and prohibits cancellation/reversal affordances.
- No real account identifiers, personal financial data, credentials or live transfer requests in fixtures.
