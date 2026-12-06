# iPhone builds come out of GitHub unsigned and SideStore signs them on the phone

The iPhone version is for a friend's own fork, and nobody involved has a Mac or a paid Apple developer account. Apple
only lets a Mac build an iPhone app, so GitHub's Mac machines build both apps, and they build them unsigned, because a
signed build needs Apple's certificate in GitHub Secrets, which the key rule in `docs/plan.md` 2 forbids. SideStore
then signs each app on the phone with the friend's free Apple ID, and installs updates from a source file on their
own website, the way Obtainium does on Android.

## Considered Options

- **Signing on GitHub with a paid account:** needs the certificate and its password in GitHub Secrets, so it breaks
  the key rule.
- **TestFlight or the App Store:** a paid account, Apple's review and the certificate again.
- **Building on the friend's own computer:** they have Windows, and Apple's tools only run on a Mac.

## Consequences

- A free Apple ID signs for 7 days at a time and a few apps at once, so SideStore has to refresh both apps every week.
- Apple Health needs a paid account, so it's built but switched off in Talon's settings file until someone pays.
- SideStore may add the friend's team to the bundle ID, and Google's iOS sign-in checks it. Their phone settles it.
- The permissions an app needs go in through the build's own ad-hoc signature, since Flet has no iPhone entitlements
  option, and whether SideStore keeps them is also settled on the phone.
