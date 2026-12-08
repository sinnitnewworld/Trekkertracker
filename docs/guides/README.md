# Trekker Tracker user guides

Step-by-step guides with pictures of the real screens. **In every picture, the red outline shows what to press or
look at.**

## Two ways to read

1. **By role.** Open your own guide. Each one has three parts:
   - **First time:** what you do once, to get set up.
   - **Second time:** your first normal working day, step by step, with every screen explained.
   - **Every time after:** the short routine you follow forever, plus the weekly and seasonal jobs.
2. **All together.** [Everyone together](TOGETHER.md) follows one season and one trek day in order. At each step
   it shows what each person does at that moment, and what the others see because of it.

| Role | What they do | Where | Guide |
|---|---|---|---|
| Platform admin | Adds sites and people | Laptop, `/admin.html` | [Platform admin](roles/platform-admin.md) |
| Site lead | Runs one site: map, treks, phones, approvals | Laptop, dashboard `/` | [Site lead](roles/site-lead.md) |
| Operator | Watches the trail, handles alerts, checks the AI | Laptop, dashboard `/` | [Operator](roles/operator.md) |
| Pilot | Flies the drone where the station says | Phone, `/pilot.html` | [Pilot](roles/pilot.md) |
| Guide | Checks groups in and out, scans wristbands | Gate phone, `/checkpoint.html` | [Guide](roles/guide.md) |
| Group leader | A trekker who shares the group's position | Own phone, `/tracker.html` | [Group leader](roles/group-leader.md) |
| Trekking company | Adds bookings, sees their own groups' progress | Laptop or phone, `/company.html` | [Trekking company](roles/company.md) |
| Authority | Sees counts, incidents and reports; asks for evidence | Laptop or phone, `/authority.html` | [Authority](roles/authority.md) |
| Support, compliance, finance | Help from our team; records and billing | Laptop | [Other roles](roles/other-roles.md) |

## Before anyone starts

- **The station** is a laptop at the site that runs everything. It works without internet. Its address on the site
  Wi-Fi is written `<station>` in these guides, for example `192.168.0.112`. Ask the site lead for it.
- **Every phone and tablet, once:** open `http://<station>/station-ca.crt` and install the certificate:
  - **Android:** Settings → Security → Install a certificate → CA certificate.
  - **iPhone:** Settings → General → VPN & Device Management → install the profile; then Settings → General →
    About → Certificate Trust Settings → switch it on.

  After that, use the `https://` addresses. Without the certificate the browser shows a warning and the camera
  won't scan.
- **Staff logins** are a username and a password. Risky actions (changing settings, people, roles or exports) also
  ask for a 6-digit code from an authenticator app (for example Google Authenticator or Microsoft Authenticator).
  The code works with the phone offline.
- **The status line** at the top of every staff screen says whether the station is healthy. Red means: switch to
  the paper pack and radio, and tell the site lead.

## About the pictures

The pictures come from the demo site, which has made-up trails, people and codes. They are made automatically by
the browser test that checks every screen (`apps/web/e2e/run.mjs`), so they match the product. To make them again
after a change:

```
E2E_GUIDE=docs/guides/img apps/web/e2e/run.sh
```

One picture shows an example, not a live result: the three second-look verdicts on the Review page (the test
doesn't record video, so no real verdict exists). The wording of each verdict is the real one.
