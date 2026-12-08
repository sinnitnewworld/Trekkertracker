# Platform admin guide

**You:** someone in our team who sets up sites and gives people their logins.
**Where:** a laptop on the station's Wi-Fi, at `https://<station>/admin.html`.
**You need:** your admin login, and the authenticator app on your phone.

[All guides](../README.md) · [Everyone together](../TOGETHER.md)

---

## First time (once)

### 1. Create your own login, on the station computer

The installer leaves the station with no logins at all. On the station computer, open Terminal and type:

```
trekker-station first-admin <your username> "<Your name>"
```

Choose a password when asked. Nobody else sees it.

### 2. Log in and set up your authenticator

Open `/admin.html` and enter your username and password.

![The login screen](../img/all-01-login.jpg)

The first time you change anything, the station asks for a code from your authenticator app. Add the account by
scanning the QR code shown when your login was made, then type the 6 digits.

![The code check before a risky change](../img/all-02-confirm-code.jpg)

### 3. Add the site

**Sites → Add a site.** Fill in:
- **Site name**, e.g. "Kumara Parvatha trail".
- **Permission reference** (forest department or DGCA letter number) and **Valid until**.
- **Power setup**, e.g. "Solar panel, 100 Ah battery and UPS".
- **How long to keep:**
  - evidence pictures, for example 30 days;
  - evidence of incidents, for example 365 days;
  - raw drone video, for example 7 days;
  - GPS positions.

  After that time, the station deletes them by itself.

![Sites page with Add site](../img/admin-01-sites.jpg)

The site shows **Not live yet** until you press **Make the site live**. Do that once the permission to fly and the
power setup are filled in, and the site lead has published the trail map.

### 4. Add the site lead

**People → Add a person.** Enter a name colleagues will recognise and a username, then press **Add and make a login**.

![Add a person](../img/admin-02-add-person.jpg)

The **temporary password** and an **authenticator QR code** are shown **once only**. Give them to the person face to
face: show them the screen to scan the QR code, and tell them the password. Never send them by message or email.

![The login, shown once](../img/admin-03-login-shown-once.jpg)

Press **Done**, then on their row press **Give a role**. Choose **Site lead** and the site, then press **Give role**.

![Give a role](../img/admin-04-give-role.jpg)

From now on the site lead runs the site. You only come back for new people and new companies.

---

## Second time: adding the rest of the team

Do this when the site lead tells you who is working this season.

1. **People → Add a person** for each operator, pilot and guide. Give each their login face to face, as in step 4.
2. **Give a role** to each one: **Operator**, **Pilot** or **Guide**, at the site.
3. **Guides** log in on the gate phone with a name and a PIN, not a password. On the guide's row press **New PIN** and
   tell them the PIN.
4. **Trekking companies → Add**: the company name. Then add the company's manager as a person, with the role
   **Company manager** for that company. Add their staff the same way, with **Company viewer** or **Company guide**.
   ![Trekking companies](../img/admin-05-companies.jpg)
5. **Forest department or other authority**: add their people with the role **Authority viewer** (sees counts and
   reports) or **Authority approver** (can also approve evidence exports), at the site.

---

## Every time after (forever)

- **Someone new joins:** Add a person → Give a role, as above.
- **Someone forgets their password or loses their phone:** on their row press **New password and code**. The old
  login stops working at once.
- **Someone leaves:** press **Disable** on their row straight away. Their login stops working; their past work stays
  in the records under their name. **Enable** brings it back.
- **A guide forgets their PIN:** **New PIN**.
- **Each season:** check each site's permission reference is still valid, and update **Valid until**.
- **Never** share one login between two people. Everything a login does is recorded under that person's name.

## When something goes wrong

| What you see | What to do |
|---|---|
| "Wrong username or password" | Check the username. If still wrong, another admin can make you a new password |
| The code is refused | Check that your phone's clock is set automatically; the code changes every 30 seconds |
| The page shows a certificate warning | Install the certificate (see [Before anyone starts](../README.md#before-anyone-starts)) |

## How your work connects to others

- **Before** the site lead can do anything, you add the site and the site lead (steps 3–4).
- The **guides' PINs** you make are what they type on the gate phone ([Guide guide](guide.md)).
- **Company managers** you add see their own groups ([Trekking company guide](company.md)).
