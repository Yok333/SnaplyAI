# Sign the program (Windows)

The two programs have no digital signature. So Windows SmartScreen says
"Windows protected your PC" the first time, and some people stop there.

A certificate from a Certificate Authority removes that warning. It costs
money, and the certificate authority checks who you are before it gives you
the certificate.

## What it costs (checked in December 2026)

| Option | Price | Notes |
| --- | --- | --- |
| Certum Open Source, in the cloud | about €49 a year | For open source projects, to a person. LightSeeAI is MIT and public, so it fits. Check their conditions. |
| Certum standard (OV), in the cloud | from €209 a year | Any project. |
| SSL.com OV | $129 a year | Plus the place for the key: a YubiKey for $379, or cloud signing from about $180. |
| DigiCert OV | from about $696 a year | Includes their cloud key. |
| EV certificate | $349 a year and up | Only for a registered company, and since 2024 it does **not** skip SmartScreen. Do not buy it for this. |
| Microsoft Azure Artifact Signing | $9.99 a month | Only for some countries. A person in the USA or Canada, or a company in a list of countries. Not for Sweden. |
| Self-signed certificate | free | Works on your PC only. For other people, Windows blocks the program. |

Since June 2023 the private key must be in hardware or in the cloud. A USB
token or a cloud service comes with the certificate.

## The steps with Certum Open Source

1. Open the shop of Certum and choose the code signing certificate that fits
   open source: <https://shop.certum.eu/code-signing.html>
2. Send the documents they ask for, and wait for the check. It takes some days.
3. You get an account for their cloud signing (SimplySign). Install it on your
   PC and sign in.
4. Build the programs and sign them, in the folder where the `.exe` are:

   ```
   signtool sign /a /fd SHA256 /tr http://timestamp.digicert.com /td SHA256 LightSeeAI.exe
   signtool sign /a /fd SHA256 /tr http://timestamp.digicert.com /td SHA256 "LightSeeAI Setup.exe"
   ```

5. Check the signature: right click on the file, Properties, Digital
   Signatures. It must say your name.

## Sign in GitHub, when you build there

The workflow `.github/workflows/build.yml` has a step for signing. It runs only
when the repository has two secrets:

- `SIGN_CERT_PFX_BASE64`: the certificate, in a `.pfx` file, in base64.
- `SIGN_CERT_PASSWORD`: the password of that `.pfx` file.

Cloud signing (SimplySign) keeps the key out of your computer, so you may not be
able to make the `.pfx`. In that case, sign on your PC with step 4, before you
make the release, and do not use those secrets.

To make the base64 text on Windows:

```
certutil -encode certificado.pfx certificado.txt
```

Paste the text of `certificado.txt` (the lines between BEGIN and END) in the
secret.

## After signing

- Windows shows your name in the warning, and the warning goes away as people
  download the program. A new certificate needs some downloads first.
- Delete the paragraph about "Windows protected your PC" from `README.md` and
  from the notes of the release in the workflow.

Sources, December 2026: [Microsoft, code signing
options](https://learn.microsoft.com/windows/apps/package-and-deploy/code-signing-options),
[Certum shop](https://shop.certum.eu/code-signing.html), [SSL.com
prices](https://www.ssl.com/certificates/code-signing/buy/).
