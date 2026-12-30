# Verification

Branch `feat/chank-4-modernization` · [Isolated lab](../qa/README.md)

| Check | Passed |
| --- | ---: |
| Python 3.12 and 3.14 | 118 each |
| Compose and deployment | 6 |
| Frontend | 23 |
| Java 25 | 4 |
| Browser and axe checks | 68 screens |
| Responsive layout | 352 cases |

- [x] Review baseline, UI, server lifecycle, Java plugins and access controls.
- [x] Check login and all 16 sections in Chromium and WebKit.
- [x] Check keyboard navigation, four themes and 22 viewport widths.
- [x] Verify Chunky pause, sleep, resume, cancellation and completion.
- [x] Compare MiniMOTD and proxy replies. Verify status while Java is stopped.
- [x] Download Paper 26.2 #134. Reject an in-place rollback from #135.
- [x] Verify the Mojang JAR before downtime. Reuse its cache offline.
- [x] Switch Paper 26.2 #135 → 26.3 #278 → 26.2 #135 via backup.
- [x] Interrupt a trial and recover the original world.
- [x] Check login, inventory, moderation, media, schedules, YAML and ZIP restore.
- [x] Build the read-only Docker image, refresh screenshots and verify documentation links.

Production, public routing, physical devices and live microphone audio are outside the lab.
